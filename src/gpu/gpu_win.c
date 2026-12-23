/* Windows half of the gpu part: run-time loading of d3d11.dll and dxgi.dll, and the life of an im_gpu (D09 T03 §5).
   Compiled with -include im_private.h so LoadLibraryW, GetProcAddress, GetModuleHandleW and
   GetModuleFileNameW remap to private import names in libim_win.a; never includes Windows or
   Direct3D SDK headers and never calls FreeLibrary. */
#include "gpu_state.h"
#include <impossible/thread.h>

typedef intptr_t (IM_D3D_CALL *im_win_farproc)(void);

__declspec(dllimport) IM_D3D_HMODULE IM_D3D_CALL GetModuleHandleW(const wchar_t *name);
__declspec(dllimport) uint32_t IM_D3D_CALL GetModuleFileNameW(IM_D3D_HMODULE module, wchar_t *buf, uint32_t size);
__declspec(dllimport) IM_D3D_HMODULE IM_D3D_CALL LoadLibraryW(const wchar_t *name);
__declspec(dllimport) im_win_farproc IM_D3D_CALL GetProcAddress(IM_D3D_HMODULE module, const char *name);

static im_mutex g_gpu_loader_lock = IM_MUTEX_INIT;
static bool g_d3d11_loaded = false;
static bool g_dxgi_loaded = false;
static PFN_im_D3D11CreateDevice g_d3d11_create_device = NULL;
static PFN_im_CreateDXGIFactory1 g_dxgi_create_factory1 = NULL;

/* Loads "<System32>\\<dll_name>" from the already-loaded kernel32.dll directory so LoadLibraryW
   never searches the executable directory or current directory. Self-contained with no helper calls
   so tests/test_seed.py verifies its entire body verbatim alongside literal-basename call sites. */
static IM_D3D_HMODULE im_gpu_load_system_dll(const wchar_t *dll_name) {
    wchar_t path[512];
    if (!dll_name) return NULL;
    IM_D3D_HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    if (!k32) return NULL;
    uint32_t len = GetModuleFileNameW(k32, path, 512u);
    if (len == 0u || len >= 512u) return NULL;
    size_t slash = (size_t)-1;
    for (size_t i = 0u; i < (size_t)len; i++) {
        if (path[i] == L'\\' || path[i] == L'/') slash = i;
    }
    if (slash == (size_t)-1) return NULL;
    size_t pos = slash + 1u;
    size_t n = 0u;
    while (dll_name[n] != L'\0') n++;
    if (pos + n + 1u > 512u) return NULL;
    for (size_t i = 0u; i <= n; i++) path[pos + i] = dll_name[i];
    return LoadLibraryW(path);
}

#ifdef IM_GPU_TEST_HOOKS
static im_test_gpu_fault g_gpu_fault = IM_GPU_FAULT_NONE;
static im_test_gpu_stats g_gpu_stats = {0};

void im_test_gpu_set_open_fault(im_test_gpu_fault fault) {
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_fault = fault;
    im_mutex_unlock(&g_gpu_loader_lock);
}

void im_test_gpu_reset_loader_cache(void) {
    im_mutex_lock(&g_gpu_loader_lock);
    g_d3d11_loaded = false;
    g_dxgi_loaded = false;
    g_d3d11_create_device = NULL;
    g_dxgi_create_factory1 = NULL;
    im_mutex_unlock(&g_gpu_loader_lock);
}

void im_test_gpu_get_stats(im_test_gpu_stats *out, bool reset) {
    im_mutex_lock(&g_gpu_loader_lock);
    if (out) *out = g_gpu_stats;
    if (reset) {
        int32_t live = g_gpu_stats.live; /* What is there stays there. */
        g_gpu_stats = (im_test_gpu_stats){ .live = live };
    }
    im_mutex_unlock(&g_gpu_loader_lock);
}

bool im_test_gpu_has_live_objects(const im_gpu *gpu, uint32_t *out_feature_level) {
    if (!gpu) return false;
    if (out_feature_level) *out_feature_level = gpu->feature_level;
    return gpu->device != NULL
        && gpu->context != NULL
        && gpu->factory != NULL
        && gpu->feature_level == IM_D3D_FEATURE_LEVEL_11_0;
}

static bool im_gpu_take_fault(im_test_gpu_fault expected) {
    im_mutex_lock(&g_gpu_loader_lock);
    bool matched = (g_gpu_fault == expected);
    if (matched) g_gpu_fault = IM_GPU_FAULT_NONE;
    im_mutex_unlock(&g_gpu_loader_lock);
    return matched;
}

/* Every call of Direct3D goes through these three (gpu_state.h), so a Release that production leaves out is a count that
   does not come back to where it was. */
static uint32_t g_gpu_driver = 0u;

/* What the next calls of a thread answer without being made, in the order in which they were asked for. */
enum { ANSWERS = 8, PLACES = 2 * ANSWERS }; /* The places above 8 are for im_test_gpu_answer_now, one for each thread. */
static struct answer {
    uint32_t thread; /* 0 where none is. */
    const char *name; /* NULL once it was given: then the reason waits for GetDeviceRemovedReason. */
    int32_t result, reason;
} g_gpu_answers[PLACES];
static struct told { /* The threads that heard of a loss and have opened no device since. */
    uint32_t thread;
} g_gpu_told[ANSWERS];
static struct given {
    uint32_t thread;
    int32_t result;
} g_gpu_given[ANSWERS];

__declspec(dllimport) uint32_t IM_D3D_CALL GetCurrentThreadId(void);

void im_test_gpu_use_driver(im_test_gpu_driver driver) {
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_driver = driver == IM_GPU_DRIVER_CARD ? IM_D3D_DRIVER_TYPE_HARDWARE : driver == IM_GPU_DRIVER_SOFTWARE ? IM_D3D_DRIVER_TYPE_WARP : 0u;
    im_mutex_unlock(&g_gpu_loader_lock);
}

im_test_gpu_driver im_test_gpu_used_driver(const im_gpu *gpu) {
    return gpu->driver == IM_D3D_DRIVER_TYPE_WARP ? IM_GPU_DRIVER_SOFTWARE : IM_GPU_DRIVER_CARD;
}

/* The ones behind it move up, so the first free place is always behind the last that waits. */
static void forget_answer(int i) {
    for (; i + 1 < PLACES; i++) g_gpu_answers[i] = g_gpu_answers[i + 1];
    g_gpu_answers[PLACES - 1] = (struct answer){0};
}

void im_test_gpu_answer_next(const char *name, int32_t result, int32_t reason) {
    uint32_t me = GetCurrentThreadId();
    im_mutex_lock(&g_gpu_loader_lock);
    int i = 0;
    while (i < ANSWERS && g_gpu_answers[i].thread) {
        if (!name && g_gpu_answers[i].thread == me) forget_answer(i);
        else i++;
    }
    if (name && i < ANSWERS) g_gpu_answers[i] = (struct answer){ .thread = me, .name = name, .result = result, .reason = reason };
    im_mutex_unlock(&g_gpu_loader_lock);
}

void im_test_gpu_answer_now(const char *name, int32_t result) {
    im_mutex_lock(&g_gpu_loader_lock);
    for (int i = PLACES - 1; i > 0; i--) g_gpu_answers[i] = g_gpu_answers[i - 1];
    g_gpu_answers[0] = (struct answer){ .thread = GetCurrentThreadId(), .name = name, .result = result };
    im_mutex_unlock(&g_gpu_loader_lock);
}

void im_test_gpu_fail_next(const char *name) {
    im_test_gpu_answer_next(name, IM_D3D_E_FAIL, 0);
}

static bool same_text(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

static bool ends_with(const char *text, const char *end) {
    for (; *text; text++) {
        if (same_text(text, end)) return true;
    }
    return false;
}

/* Whether this thread heard of a loss, and with set or clear what it is from now on. The lock is held. */
static bool told_of_loss(uint32_t me, bool set, bool clear) {
    struct told *place = NULL;
    for (int i = 0; i < ANSWERS; i++) {
        if (g_gpu_told[i].thread == me) {
            if (clear) g_gpu_told[i].thread = 0u;
            return true;
        }
        if (!g_gpu_told[i].thread) place = &g_gpu_told[i];
    }
    if (set && place) place->thread = me;
    return false;
}

static void count_call(uint32_t me, const char *name) {
    g_gpu_stats.calls++;
    if (!ends_with(name, "_Release") && !ends_with(name, "_UnregisterOcclusionStatus") && told_of_loss(me, false, false)) g_gpu_stats.after_loss++;
}

bool im_test_gpu_fails(const char *name) {
    uint32_t me = GetCurrentThreadId();
    bool asks = same_text(name, "ID3D11Device_GetDeviceRemovedReason"), fails = false;
    im_mutex_lock(&g_gpu_loader_lock);
    count_call(me, name);
    for (int i = 0; i < PLACES && !fails; i++) {
        struct answer *next = &g_gpu_answers[i];
        if (next->thread != me || (asks ? next->name != NULL : !next->name || !same_text(next->name, name))) continue;
        int32_t result = asks ? next->reason : next->result;
        next->name = NULL;
        if (asks || !next->reason) forget_answer(i);
        if (im_gpu_is_loss(result)) (void)told_of_loss(me, true, false);
        for (int k = 0; k < ANSWERS; k++) {
            if (g_gpu_given[k].thread && g_gpu_given[k].thread != me) continue;
            g_gpu_given[k] = (struct given){ .thread = me, .result = result };
            break;
        }
        fails = true;
    }
    im_mutex_unlock(&g_gpu_loader_lock);
    return fails;
}

int32_t im_test_gpu_failure(void) {
    uint32_t me = GetCurrentThreadId();
    int32_t result = IM_D3D_E_FAIL;
    im_mutex_lock(&g_gpu_loader_lock);
    for (int i = 0; i < ANSWERS; i++) {
        if (g_gpu_given[i].thread != me) continue;
        result = g_gpu_given[i].result;
        g_gpu_given[i].thread = 0u;
        break;
    }
    im_mutex_unlock(&g_gpu_loader_lock);
    return result;
}

int32_t im_test_gpu_made(const char *name, int32_t result) {
    static const char *const nothing[] = { "_CheckMultisampleQualityLevels", "_GetDeviceRemovedReason", "_Map", "_Present", "_ResizeBuffers", "_MakeWindowAssociation", "_RegisterOcclusionStatusWindow" };
    if (IM_D3D_FAILED(result)) return result;
    for (size_t i = 0u; i < sizeof nothing / sizeof nothing[0]; i++) {
        if (ends_with(name, nothing[i])) return result;
    }
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.live++;
    im_mutex_unlock(&g_gpu_loader_lock);
    return result;
}

static void watch_is(const void *factory, uint32_t cookie, bool begins) {
    static uint32_t cookies[64];
    static const void *taken[64]; /* The factory that gave it. */
    int found = -1, place = -1;
    im_mutex_lock(&g_gpu_loader_lock);
    for (int i = 0; i < 64; i++) {
        if (taken[i] == factory && cookies[i] == cookie) found = i;
        else if (!taken[i]) place = i;
    }
    if (begins) {
        g_gpu_stats.watched++;
        if (found >= 0 || place < 0) g_gpu_stats.wrong_cookies++;
        else {
            cookies[place] = cookie;
            taken[place] = factory;
        }
    } else {
        g_gpu_stats.unwatched++;
        if (found < 0) g_gpu_stats.wrong_cookies++;
        else taken[found] = NULL;
    }
    im_mutex_unlock(&g_gpu_loader_lock);
}

static const IM_IDXGIFactory2Vtbl *g_real_factory;

static IM_D3D_HRESULT IM_D3D_CALL spy_register(IM_IDXGIFactory2 *This, IM_D3D_HWND window, uint32_t message, uint32_t *cookie) {
    IM_D3D_HRESULT result = g_real_factory->RegisterOcclusionStatusWindow(This, window, message, cookie);
    if (!IM_D3D_FAILED(result)) watch_is(This, *cookie, true);
    return result;
}

static void IM_D3D_CALL spy_unregister(IM_IDXGIFactory2 *This, uint32_t cookie) {
    watch_is(This, cookie, false);
    g_real_factory->UnregisterOcclusionStatus(This, cookie);
}

void im_test_gpu_spy_watch(im_gpu *gpu) {
    static union { IM_IDXGIFactory2Vtbl named; void *slots[64]; } spy; /* Windows' own table is longer than the part that is listed. */
    if (gpu->factory->lpVtbl == &spy.named) return;
    g_real_factory = gpu->factory->lpVtbl;
    for (int i = 0; i < 64; i++) spy.slots[i] = ((void *const *)(const void *)g_real_factory)[i];
    spy.named.RegisterOcclusionStatusWindow = spy_register;
    spy.named.UnregisterOcclusionStatus = spy_unregister;
    gpu->factory->lpVtbl = &spy.named;
}

void im_test_gpu_seen(const char *name) {
    im_mutex_lock(&g_gpu_loader_lock);
    count_call(GetCurrentThreadId(), name);
    if (same_text(name, "ID3D11Device_Release")) g_gpu_stats.device_released++;
    else if (same_text(name, "ID3D11DeviceContext_Release")) g_gpu_stats.context_released++;
    else if (same_text(name, "IDXGIFactory2_Release")) g_gpu_stats.factory_released++;
    else if (ends_with(name, "_Release")) g_gpu_stats.live--;
    im_mutex_unlock(&g_gpu_loader_lock);
}
#endif

static im_gpu_status im_gpu_ensure_loaded(
    PFN_im_D3D11CreateDevice *out_create_device,
    PFN_im_CreateDXGIFactory1 *out_create_factory) {
    im_gpu_status status = IM_GPU_OK;
    im_mutex_lock(&g_gpu_loader_lock);

    /* Load dxgi.dll from System32 before d3d11.dll: d3d11.dll imports dxgi.dll by basename, so
       having System32\dxgi.dll already loaded prevents Windows from resolving it to an app-local decoy. */
    if (!g_dxgi_loaded) {
        bool allow_load = true;
        void *raw_dxgi = NULL;
        IM_D3D_HMODULE dxgi_mod = NULL;
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.load_dxgi_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_LOAD_DXGI) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            allow_load = false;
        }
#endif
        if (allow_load) {
            IM_D3D_HMODULE loaded_dxgi = im_gpu_load_system_dll(L"dxgi.dll");
            if (loaded_dxgi) raw_dxgi = (void *)GetProcAddress(loaded_dxgi, "CreateDXGIFactory1");
            dxgi_mod = loaded_dxgi;
        }
        if (!dxgi_mod) {
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
        g_dxgi_loaded = true;
        PFN_im_CreateDXGIFactory1 fn_dxgi = (PFN_im_CreateDXGIFactory1)raw_dxgi;
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.lookup_dxgi_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_EXPORT_DXGI) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            fn_dxgi = NULL;
        }
#endif
        g_dxgi_create_factory1 = fn_dxgi;
    }
    if (!g_dxgi_create_factory1) {
        status = IM_GPU_NO_EXPORT;
        goto unlock;
    }

    if (!g_d3d11_loaded) {
        bool allow_load = true;
        void *raw_d3d = NULL;
        IM_D3D_HMODULE d3d11_mod = NULL;
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.load_d3d11_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_LOAD_D3D11) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            allow_load = false;
        }
#endif
        if (allow_load) {
            IM_D3D_HMODULE loaded_d3d = im_gpu_load_system_dll(L"d3d11.dll");
            if (loaded_d3d) raw_d3d = (void *)GetProcAddress(loaded_d3d, "D3D11CreateDevice");
            d3d11_mod = loaded_d3d;
        }
        if (!d3d11_mod) {
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
        g_d3d11_loaded = true;
        PFN_im_D3D11CreateDevice fn_d3d = (PFN_im_D3D11CreateDevice)raw_d3d;
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.lookup_d3d11_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_EXPORT_D3D11) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            fn_d3d = NULL;
        }
#endif
        g_d3d11_create_device = fn_d3d;
    }
    if (!g_d3d11_create_device) {
        status = IM_GPU_NO_EXPORT;
        goto unlock;
    }

    *out_create_device = g_d3d11_create_device;
    *out_create_factory = g_dxgi_create_factory1;

unlock:
    im_mutex_unlock(&g_gpu_loader_lock);
    return status;
}

/* Fills the device, its context, the factory and what they are, or leaves out as it is. */
static im_gpu_status open_device(im_gpu *out) {
    PFN_im_D3D11CreateDevice fn_create_device = NULL;
    PFN_im_CreateDXGIFactory1 fn_create_factory = NULL;
    im_gpu_status load_status = im_gpu_ensure_loaded(&fn_create_device, &fn_create_factory);
    if (load_status != IM_GPU_OK) return load_status;

    const uint32_t required_level = IM_D3D_FEATURE_LEVEL_11_0;
    uint32_t actual_level = 0u;
    IM_ID3D11Device *device = NULL;
    IM_ID3D11DeviceContext *context = NULL;
    IM_D3D_HRESULT hr = IM_DXGI_ERROR_UNSUPPORTED;

    bool inject_no_fl = false;
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.create_device_calls++;
    im_mutex_unlock(&g_gpu_loader_lock);
    inject_no_fl = im_gpu_take_fault(IM_GPU_FAULT_FEATURE_LEVEL);
#endif

    uint32_t driver = IM_D3D_DRIVER_TYPE_HARDWARE;
    bool only_this = false; /* A test asked for one of the two. */
#ifdef IM_GPU_TEST_HOOKS
    if (g_gpu_driver) {
        driver = g_gpu_driver;
        only_this = true;
    }
#endif
    if (!inject_no_fl) {
        hr = fn_create_device(
            NULL,
            driver,
            NULL,
            0u,
            &required_level,
            1u,
            IM_D3D11_SDK_VERSION,
            &device,
            &actual_level,
            &context);
    }
    if (IM_D3D_FAILED(hr) || !device || !context || actual_level != IM_D3D_FEATURE_LEVEL_11_0) {
        if (context) {
            IM_ID3D11DeviceContext_Release(context);
            context = NULL;
        }
        if (device) {
            IM_ID3D11Device_Release(device);
            device = NULL;
        }
        actual_level = 0u;
        hr = IM_DXGI_ERROR_UNSUPPORTED;
        if (!inject_no_fl && !only_this) {
            driver = IM_D3D_DRIVER_TYPE_WARP;
            hr = fn_create_device(
                NULL,
                driver,
                NULL,
                0u,
                &required_level,
                1u,
                IM_D3D11_SDK_VERSION,
                &device,
                &actual_level,
                &context);
        }
    }
    if (IM_D3D_FAILED(hr) || !device || !context || actual_level != IM_D3D_FEATURE_LEVEL_11_0) {
        if (context) IM_ID3D11DeviceContext_Release(context);
        if (device) IM_ID3D11Device_Release(device);
        return IM_GPU_NO_FEATURE_LEVEL;
    }
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.device_acquired++;
    g_gpu_stats.context_acquired++;
    (void)told_of_loss(GetCurrentThreadId(), false, true);
    im_mutex_unlock(&g_gpu_loader_lock);
#endif

    IM_IDXGIFactory2 *factory = NULL;
    hr = IM_DXGI_ERROR_UNSUPPORTED;
    bool inject_fac_fail = false;
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.create_factory_calls++;
    im_mutex_unlock(&g_gpu_loader_lock);
    inject_fac_fail = im_gpu_take_fault(IM_GPU_FAULT_FACTORY);
#endif
    if (!inject_fac_fail) {
        hr = fn_create_factory(&IM_IID_IDXGIFactory2, (void **)&factory);
    }
    if (IM_D3D_FAILED(hr) || !factory) {
        if (factory) IM_IDXGIFactory2_Release(factory);
        IM_ID3D11DeviceContext_Release(context);
        IM_ID3D11Device_Release(device);
        return IM_GPU_NO_FEATURE_LEVEL;
    }
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.factory_acquired++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif

    out->device = device;
    out->context = context;
    out->factory = factory;
    out->feature_level = actual_level;
    out->driver = driver;
    return IM_GPU_OK;
}

/* Gives back the device and what draws made on it. */
static void release_device(im_gpu *gpu) {
    im_gpu_unbind(gpu);
    for (int i = 0; i < IM_GPU_BLENDS; i++) {
        if (gpu->blends[i]) (void)IM_ID3D11BlendState_Release(gpu->blends[i]);
        gpu->blends[i] = NULL;
    }
    for (int i = 0; i < IM_GPU_SAMPLINGS; i++) {
        if (gpu->samplers[i]) (void)IM_ID3D11SamplerState_Release(gpu->samplers[i]);
        gpu->samplers[i] = NULL;
    }
    for (int i = 0; i < IM_GPU_DEPTHS; i++) {
        if (gpu->depths[i]) (void)IM_ID3D11DepthStencilState_Release(gpu->depths[i]);
        gpu->depths[i] = NULL;
    }
    if (gpu->raster) (void)IM_ID3D11RasterizerState_Release(gpu->raster);
    if (gpu->factory) (void)IM_IDXGIFactory2_Release(gpu->factory);
    if (gpu->context) (void)IM_ID3D11DeviceContext_Release(gpu->context);
    if (gpu->device) (void)IM_ID3D11Device_Release(gpu->device);
#ifdef IM_GPU_TEST_HOOKS
    gpu->removed_at = IM_GPU_REMOVED_NEVER;
#endif
    gpu->raster = NULL;
    gpu->factory = NULL;
    gpu->context = NULL;
    gpu->device = NULL;
}

im_gpu_status im_gpu_open(im_gpu **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;
    im_gpu found = {0};
    im_gpu_status status = open_device(&found);
    if (status != IM_GPU_OK) return status;

    im_gpu *gpu = NULL;
    bool inject_alloc_fail = false;
#ifdef IM_GPU_TEST_HOOKS
    inject_alloc_fail = im_gpu_take_fault(IM_GPU_FAULT_ALLOC);
#endif
    if (!inject_alloc_fail) {
        gpu = (im_gpu *)im_alloc(sizeof(*gpu));
    }
    if (!gpu) {
        release_device(&found);
        return IM_GPU_NO_MEMORY;
    }
    *gpu = found;
    *out = gpu;
    return IM_GPU_OK;
}

im_gpu_status im_gpu_recreate(im_gpu *gpu) {
    if (!gpu || gpu->closed) return IM_GPU_INVALID;
    if (!gpu->lost) return IM_GPU_OK;
    if (gpu->objects > 0u) return IM_GPU_INVALID;
    release_device(gpu); /* First: a window takes a new canvas only when the old device has let go of it. */
    im_gpu_status status = open_device(gpu);
    if (status == IM_GPU_OK) gpu->lost = false;
    return status;
}

static void free_gpu(im_gpu *gpu) {
    release_device(gpu);
    im_free(gpu);
}

void im_gpu_drop(im_gpu *gpu) {
    gpu->objects--;
    if (gpu->closed && gpu->objects == 0u) free_gpu(gpu);
}

void im_gpu_close(im_gpu *gpu) {
    if (!gpu || gpu->closed) return;
    gpu->closed = true;
    if (gpu->objects == 0u) free_gpu(gpu);
}
