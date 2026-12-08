/* Windows half of the gpu part: run-time loading of d3d11.dll and dxgi.dll (D09 T03 §5).
   Compiled with -include im_private.h so LoadLibraryW and GetProcAddress remap to private
   import names in libim_win.a; never includes Windows or Direct3D SDK headers and never calls FreeLibrary. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <impossible/base.h>
#include <impossible/gpu.h>
#include <impossible/thread.h>
#include "im_d3d.h"

#ifdef IM_GPU_TEST_HOOKS
#include "gpu_hooks.h"
#endif

typedef intptr_t (IM_D3D_CALL *im_win_farproc)(void);

__declspec(dllimport) IM_D3D_HMODULE IM_D3D_CALL LoadLibraryW(const wchar_t *name);
__declspec(dllimport) im_win_farproc IM_D3D_CALL GetProcAddress(IM_D3D_HMODULE module, const char *name);

struct im_gpu {
    IM_ID3D11Device *device;
    IM_ID3D11DeviceContext *context;
    IM_IDXGIFactory2 *factory;
    uint32_t feature_level;
};

static im_mutex g_gpu_loader_lock = IM_MUTEX_INIT;
static PFN_im_D3D11CreateDevice g_d3d11_create_device = NULL;
static PFN_im_CreateDXGIFactory1 g_dxgi_create_factory1 = NULL;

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
    g_d3d11_create_device = NULL;
    g_dxgi_create_factory1 = NULL;
    im_mutex_unlock(&g_gpu_loader_lock);
}

void im_test_gpu_get_stats(im_test_gpu_stats *out, bool reset) {
    im_mutex_lock(&g_gpu_loader_lock);
    if (out) *out = g_gpu_stats;
    if (reset) memset(&g_gpu_stats, 0, sizeof(g_gpu_stats));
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

static im_test_gpu_fault im_gpu_take_fault(im_test_gpu_fault expected) {
    im_mutex_lock(&g_gpu_loader_lock);
    im_test_gpu_fault got = IM_GPU_FAULT_NONE;
    if (g_gpu_fault == expected) {
        got = g_gpu_fault;
        g_gpu_fault = IM_GPU_FAULT_NONE;
    }
    im_mutex_unlock(&g_gpu_loader_lock);
    return got;
}
#endif

static void im_gpu_release_device(IM_ID3D11Device *device) {
    if (!device) return;
    IM_ID3D11Device_Release(device);
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.device_released++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif
}

static void im_gpu_release_context(IM_ID3D11DeviceContext *context) {
    if (!context) return;
    IM_ID3D11DeviceContext_Release(context);
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.context_released++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif
}

static void im_gpu_release_factory(IM_IDXGIFactory2 *factory) {
    if (!factory) return;
    IM_IDXGIFactory2_Release(factory);
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.factory_released++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif
}

static im_gpu_status im_gpu_ensure_loaded(
    PFN_im_D3D11CreateDevice *out_create_device,
    PFN_im_CreateDXGIFactory1 *out_create_factory) {
    im_gpu_status status = IM_GPU_OK;
    im_mutex_lock(&g_gpu_loader_lock);

    if (!g_d3d11_create_device) {
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.load_d3d11_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_LOAD_D3D11) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
#endif
        void *raw_d3d = NULL;
        IM_D3D_HMODULE d3d11_mod = LoadLibraryW(L"d3d11.dll");
        if (d3d11_mod) raw_d3d = (void *)GetProcAddress(d3d11_mod, "D3D11CreateDevice");
        PFN_im_D3D11CreateDevice fn_d3d = (PFN_im_D3D11CreateDevice)raw_d3d;
        if (!d3d11_mod) {
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.lookup_d3d11_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_EXPORT_D3D11) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            fn_d3d = NULL;
        }
#endif
        if (!fn_d3d) {
            status = IM_GPU_NO_EXPORT;
            goto unlock;
        }
        g_d3d11_create_device = fn_d3d;
    }

    if (!g_dxgi_create_factory1) {
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.load_dxgi_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_LOAD_DXGI) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
#endif
        void *raw_dxgi = NULL;
        IM_D3D_HMODULE dxgi_mod = LoadLibraryW(L"dxgi.dll");
        if (dxgi_mod) raw_dxgi = (void *)GetProcAddress(dxgi_mod, "CreateDXGIFactory1");
        PFN_im_CreateDXGIFactory1 fn_dxgi = (PFN_im_CreateDXGIFactory1)raw_dxgi;
        if (!dxgi_mod) {
            status = IM_GPU_NO_DLL;
            goto unlock;
        }
#ifdef IM_GPU_TEST_HOOKS
        g_gpu_stats.lookup_dxgi_calls++;
        if (g_gpu_fault == IM_GPU_FAULT_EXPORT_DXGI) {
            g_gpu_fault = IM_GPU_FAULT_NONE;
            fn_dxgi = NULL;
        }
#endif
        if (!fn_dxgi) {
            status = IM_GPU_NO_EXPORT;
            goto unlock;
        }
        g_dxgi_create_factory1 = fn_dxgi;
    }

    *out_create_device = g_d3d11_create_device;
    *out_create_factory = g_dxgi_create_factory1;

unlock:
    im_mutex_unlock(&g_gpu_loader_lock);
    return status;
}

im_gpu_status im_gpu_open(im_gpu **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;

    PFN_im_D3D11CreateDevice fn_create_device = NULL;
    PFN_im_CreateDXGIFactory1 fn_create_factory = NULL;
    im_gpu_status load_status = im_gpu_ensure_loaded(&fn_create_device, &fn_create_factory);
    if (load_status != IM_GPU_OK) return load_status;

    const uint32_t required_level = IM_D3D_FEATURE_LEVEL_11_0;
    uint32_t actual_level = 0u;
    IM_ID3D11Device *device = NULL;
    IM_ID3D11DeviceContext *context = NULL;
    IM_D3D_HRESULT hr = IM_DXGI_ERROR_UNSUPPORTED;

#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.create_device_calls++;
    im_mutex_unlock(&g_gpu_loader_lock);
    if (im_gpu_take_fault(IM_GPU_FAULT_FEATURE_LEVEL) == IM_GPU_FAULT_FEATURE_LEVEL) {
        return IM_GPU_NO_FEATURE_LEVEL;
    }
#endif

    hr = fn_create_device(
        NULL,
        IM_D3D_DRIVER_TYPE_HARDWARE,
        NULL,
        0u,
        &required_level,
        1u,
        IM_D3D11_SDK_VERSION,
        &device,
        &actual_level,
        &context);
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
        hr = fn_create_device(
            NULL,
            IM_D3D_DRIVER_TYPE_WARP,
            NULL,
            0u,
            &required_level,
            1u,
            IM_D3D11_SDK_VERSION,
            &device,
            &actual_level,
            &context);
        if (IM_D3D_FAILED(hr) || !device || !context || actual_level != IM_D3D_FEATURE_LEVEL_11_0) {
            if (context) IM_ID3D11DeviceContext_Release(context);
            if (device) IM_ID3D11Device_Release(device);
            return IM_GPU_NO_FEATURE_LEVEL;
        }
    }
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.device_acquired++;
    g_gpu_stats.context_acquired++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif

    IM_IDXGIFactory2 *factory = NULL;
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.create_factory_calls++;
    im_mutex_unlock(&g_gpu_loader_lock);
    if (im_gpu_take_fault(IM_GPU_FAULT_FACTORY) == IM_GPU_FAULT_FACTORY) {
        im_gpu_release_context(context);
        im_gpu_release_device(device);
        return IM_GPU_NO_FEATURE_LEVEL;
    }
#endif
    hr = fn_create_factory(&IM_IID_IDXGIFactory2, (void **)&factory);
    if (IM_D3D_FAILED(hr) || !factory) {
        if (factory) IM_IDXGIFactory2_Release(factory);
        im_gpu_release_context(context);
        im_gpu_release_device(device);
        return IM_GPU_NO_FEATURE_LEVEL;
    }
#ifdef IM_GPU_TEST_HOOKS
    im_mutex_lock(&g_gpu_loader_lock);
    g_gpu_stats.factory_acquired++;
    im_mutex_unlock(&g_gpu_loader_lock);
#endif

    im_gpu *gpu = NULL;
#ifdef IM_GPU_TEST_HOOKS
    if (im_gpu_take_fault(IM_GPU_FAULT_ALLOC) != IM_GPU_FAULT_ALLOC) {
        gpu = (im_gpu *)im_alloc(sizeof(*gpu));
    }
#else
    gpu = (im_gpu *)im_alloc(sizeof(*gpu));
#endif
    if (!gpu) {
        im_gpu_release_factory(factory);
        im_gpu_release_context(context);
        im_gpu_release_device(device);
        return IM_GPU_NO_MEMORY;
    }

    gpu->device = device;
    gpu->context = context;
    gpu->factory = factory;
    gpu->feature_level = actual_level;
    *out = gpu;
    return IM_GPU_OK;
}

void im_gpu_close(im_gpu *gpu) {
    if (!gpu) return;
    im_gpu_release_factory(gpu->factory);
    im_gpu_release_context(gpu->context);
    im_gpu_release_device(gpu->device);
    gpu->factory = NULL;
    gpu->context = NULL;
    gpu->device = NULL;
    gpu->feature_level = 0u;
    im_free(gpu);
}
