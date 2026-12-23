/* Test-only fault and telemetry hooks for src/gpu/.
   Compiled only when IM_GPU_TEST_HOOKS is defined (ImpossibleGpuTest); never linked into shipping targets. */
#pragma once
#include <impossible/gpu.h>
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum im_test_gpu_fault {
    IM_GPU_FAULT_NONE = 0,
    IM_GPU_FAULT_LOAD_D3D11 = 1,
    IM_GPU_FAULT_EXPORT_D3D11 = 2,
    IM_GPU_FAULT_LOAD_DXGI = 3,
    IM_GPU_FAULT_EXPORT_DXGI = 4,
    IM_GPU_FAULT_FEATURE_LEVEL = 5,
    IM_GPU_FAULT_FACTORY = 6,
    IM_GPU_FAULT_ALLOC = 7
} im_test_gpu_fault;

typedef struct im_test_gpu_stats {
    uint32_t load_d3d11_calls;
    uint32_t lookup_d3d11_calls;
    uint32_t load_dxgi_calls;
    uint32_t lookup_dxgi_calls;
    uint32_t create_device_calls;
    uint32_t create_factory_calls;
    uint32_t device_acquired;
    uint32_t context_acquired;
    uint32_t factory_acquired;
    uint32_t device_released;
    uint32_t context_released;
    uint32_t factory_released;
    uint32_t calls; /* Of Direct3D and DXGI, a Release included. */
    uint32_t after_loss; /* Those but Release that a thread made after a loss was told to it and before it opened a device. */
    uint32_t watched, unwatched, wrong_cookies; /* Windows that it was asked to watch, those taken back, and those taken back with a number that was not given or twice. */
    int32_t live;   /* Objects of them that were made and not released, without the device, its context and the factory. */
} im_test_gpu_stats;

/* Which device im_gpu_open takes: the first that opens, as in a program, or one of the two and never the other. */
typedef enum im_test_gpu_driver { IM_GPU_DRIVER_ANY = 0, IM_GPU_DRIVER_CARD = 1, IM_GPU_DRIVER_SOFTWARE = 2 } im_test_gpu_driver;
void im_test_gpu_use_driver(im_test_gpu_driver driver);
im_test_gpu_driver im_test_gpu_used_driver(const im_gpu *gpu);

/* The next call of this name that this thread makes, such as "ID3D11Device_CreateBuffer", is not made and gives result. With a
   reason other than 0 the next GetDeviceRemovedReason after it gives that. Up to 8 wait at a time, and of one name each
   gets its call in turn. NULL takes back what this thread asked for. */
void im_test_gpu_answer_next(const char *name, int32_t result, int32_t reason);

/* The same before all that wait, for the call that comes at once. */
void im_test_gpu_answer_now(const char *name, int32_t result);

/* im_test_gpu_answer_next with E_FAIL and a device that is still there. */
void im_test_gpu_fail_next(const char *name);

/* Windows takes the device of gpu away: when its next picture is shown, when a canvas of it next changes its size, or now.
   It happens once. A call that Windows is not asked about, as for a hidden window or the same size, leaves it waiting. It
   waits as long as this device lives, so the one that im_gpu_recreate opens after another loss knows nothing of it. */
typedef enum im_test_gpu_moment { IM_GPU_REMOVED_NEVER = 0, IM_GPU_REMOVED_AT_PRESENT = 1, IM_GPU_REMOVED_AT_RESIZE = 2, IM_GPU_REMOVED_NOW = 3 } im_test_gpu_moment;
void im_test_gpu_remove_device(im_gpu *gpu, im_test_gpu_moment when);

/* What device.c says just before it makes the call of that name. */
void im_test_gpu_reach(im_gpu *gpu, im_test_gpu_moment when, const char *name);

/* What im_d3d.h calls in the test build around each call of Direct3D (gpu_state.h). */
bool im_test_gpu_fails(const char *name);
int32_t im_test_gpu_failure(void);
int32_t im_test_gpu_made(const char *name, int32_t result);
void im_test_gpu_seen(const char *name);

/* Windows was asked by a canvas to watch its window, or is about to be told to stop: counted with the number that Windows gave (IM_GPU_WATCHED). */
void im_test_gpu_watched(const void *factory, uint32_t cookie, bool begins);

/* Arms one-shot fault injection at the specified loader/creation operation boundary. */
void im_test_gpu_set_open_fault(im_test_gpu_fault fault);

/* Resets the cached module/export pointers so subsequent calls re-enter LoadLibraryW/GetProcAddress. */
void im_test_gpu_reset_loader_cache(void);

/* Copies and optionally zeroes the accumulated loader and COM ownership counters. */
void im_test_gpu_get_stats(im_test_gpu_stats *out, bool reset);

/* Returns true when gpu holds a non-null D3D11 device, immediate context, and DXGI factory at feature level 11.0. */
bool im_test_gpu_has_live_objects(const im_gpu *gpu, uint32_t *out_feature_level);

#ifdef __cplusplus
}
#endif
