/* The same program, and its build says that it is a Desktop program. */
#include <impossible/gpu.h>

int im_main(void) {
    im_gpu *gpu = NULL;
    im_gpu_status status = im_gpu_open(&gpu);
    if (status != IM_GPU_OK) return im_print("no graphics card: the processor draws\n") ? 0 : 1; /* It starts without one too. */
    im_gpu_close(gpu);
    return 0;
}
