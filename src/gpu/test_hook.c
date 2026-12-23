/* Takes the device of one im_gpu away for a test (D09 T03 §8). Only ImpossibleGpuTest has this file.
   Direct3D 11 has no call that removes a device, so the call that would tell of it is not made and gives that result. */
#include "gpu_state.h"

void im_test_gpu_remove_device(im_gpu *gpu, im_test_gpu_moment when) {
    gpu->removed_at = when;
    if (when != IM_GPU_REMOVED_NOW) return;
    IM_ID3D11Buffer *none = NULL;
    im_test_gpu_reach(gpu, IM_GPU_REMOVED_NOW, "ID3D11Device_CreateBuffer");
    (void)im_gpu_result(gpu, IM_ID3D11Device_CreateBuffer(gpu->device, &(IM_D3D11_BUFFER_DESC){ .ByteWidth = 16u }, NULL, &none));
}

void im_test_gpu_reach(im_gpu *gpu, im_test_gpu_moment when, const char *name) {
    if (gpu->removed_at == when) im_test_gpu_answer_now(name, IM_DXGI_ERROR_DEVICE_REMOVED);
}
