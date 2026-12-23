/* Buffers, textures and programs on the graphics card (D09 T03 §6). Every number of the caller is checked before Direct3D sees it. */
#include "gpu_state.h"

enum { MOST_BYTES = 128 * 1024 * 1024, MOST_CONSTANTS = 65536, WIDEST = 16384, DEEPEST = 2048, SAMPLES = 4, MOST_INPUTS = 16, MOST_STRIDE = 2048 };

bool im_gpu_is_loss(IM_D3D_HRESULT result) {
    return result == IM_DXGI_ERROR_DEVICE_REMOVED || result == IM_DXGI_ERROR_DEVICE_HUNG || result == IM_DXGI_ERROR_DEVICE_RESET
        || result == IM_DXGI_ERROR_DRIVER_INTERNAL_ERROR;
}

im_gpu_status im_gpu_result(im_gpu *gpu, IM_D3D_HRESULT result) {
    if (IM_D3D_SUCCEEDED(result)) return IM_GPU_OK;
    if (im_gpu_is_loss(result) || IM_D3D_FAILED(IM_ID3D11Device_GetDeviceRemovedReason(gpu->device))) {
        gpu->lost = true;
        return IM_GPU_LOST;
    }
    if (result == IM_D3D_E_INVALIDARG) return IM_GPU_INVALID;
    if (result == IM_DXGI_ERROR_UNSUPPORTED) return IM_GPU_UNSUPPORTED;
    return IM_GPU_FAILED;
}

void im_gpu_unbind(im_gpu *gpu) {
    if (!gpu->bound) return;
    if (!gpu->lost) IM_ID3D11DeviceContext_ClearState(gpu->context); /* A lost one lets go when it is released itself. */
    gpu->bound = false;
}

void im_gpu_keep(im_gpu *gpu) {
    gpu->objects++;
}

uint32_t im_gpu_pixel_size(im_gpu_format format) {
    switch (format) {
    case IM_GPU_BGRA8:
    case IM_GPU_RGBA8:
    case IM_GPU_DEPTH: return 4u;
    case IM_GPU_R8: return 1u;
    case IM_GPU_RGBA16F: return 8u;
    }
    return 0u;
}

uint32_t im_gpu_dxgi_format(im_gpu_format format) {
    switch (format) {
    case IM_GPU_BGRA8: return IM_DXGI_FORMAT_B8G8R8A8_UNORM;
    case IM_GPU_RGBA8: return IM_DXGI_FORMAT_R8G8B8A8_UNORM;
    case IM_GPU_R8: return IM_DXGI_FORMAT_R8_UNORM;
    case IM_GPU_RGBA16F: return IM_DXGI_FORMAT_R16G16B16A16_FLOAT;
    case IM_GPU_DEPTH: return IM_DXGI_FORMAT_D32_FLOAT;
    }
    return IM_DXGI_FORMAT_UNKNOWN;
}

bool im_gpu_rows_fit(size_t row, uint32_t rows, size_t size, size_t pitch) {
    if (pitch < row || pitch > 0x7fffffffu || size < row) return false;
    return (size - row) / pitch >= rows - 1u;
}

/* Buffers. */

im_gpu_status im_gpu_buffer_open(im_gpu *gpu, im_gpu_buffer_kind kind, const void *bytes, size_t size, im_gpu_buffer **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;
    if (!gpu || size == 0u || size > MOST_BYTES) return IM_GPU_INVALID;
    if (kind != IM_GPU_VERTICES && kind != IM_GPU_INDICES && kind != IM_GPU_CONSTANTS) return IM_GPU_INVALID;
    if (kind == IM_GPU_CONSTANTS && (size > MOST_CONSTANTS || size % 16u != 0u)) return IM_GPU_INVALID;
    if (gpu->lost) return IM_GPU_LOST;

    im_gpu_buffer *made = im_alloc(sizeof *made);
    bool kept = kind == IM_GPU_INDICES;
    void *own = bytes && !kept ? NULL : im_alloc(size); /* Zeros, until bytes come. */
    if (!made || ((!bytes || kept) && !own)) {
        im_free(own);
        im_free(made);
        return IM_GPU_NO_MEMORY;
    }
    if (own && bytes) memcpy(own, bytes, size);
    IM_D3D11_BUFFER_DESC desc = {
        .ByteWidth = (uint32_t)size,
        .Usage = IM_D3D11_USAGE_DEFAULT,
        .BindFlags = kind == IM_GPU_VERTICES ? IM_D3D11_BIND_VERTEX_BUFFER : kind == IM_GPU_INDICES ? IM_D3D11_BIND_INDEX_BUFFER : IM_D3D11_BIND_CONSTANT_BUFFER,
    };
    IM_D3D11_SUBRESOURCE_DATA data = { .pSysMem = own ? own : bytes };
    im_gpu_status status = im_gpu_result(gpu, IM_ID3D11Device_CreateBuffer(gpu->device, &desc, &data, &made->buffer));
    if (status != IM_GPU_OK || !kept) im_free(own);
    if (status != IM_GPU_OK) {
        im_free(made);
        return status;
    }
    made->gpu = gpu;
    made->kind = kind;
    made->size = size;
    made->indices = kept ? own : NULL;
    im_gpu_keep(gpu);
    *out = made;
    return IM_GPU_OK;
}

im_gpu_status im_gpu_buffer_write(im_gpu_buffer *buffer, size_t offset, const void *bytes, size_t size) {
    if (!buffer || !bytes || size == 0u || offset > buffer->size || size > buffer->size - offset) return IM_GPU_INVALID;
    bool whole = size == buffer->size;
    if (buffer->kind == IM_GPU_CONSTANTS && !whole) return IM_GPU_INVALID;
    if (buffer->gpu->lost) return IM_GPU_LOST;
    IM_D3D11_BOX part = { .left = (uint32_t)offset, .right = (uint32_t)(offset + size), .bottom = 1u, .back = 1u };
    IM_ID3D11DeviceContext_UpdateSubresource(buffer->gpu->context, (IM_ID3D11Resource *)buffer->buffer, 0u, whole ? NULL : &part, bytes, 0u, 0u);
    if (buffer->indices) {
        memcpy((uint8_t *)buffer->indices + offset, bytes, size);
        for (int i = 0; i < IM_GPU_RANGES; i++) buffer->ranges[i].count = 0;
    }
    return IM_GPU_OK;
}

im_gpu_status im_gpu_buffer_read(im_gpu_buffer *buffer, size_t offset, void *bytes, size_t size) {
    if (!buffer || !bytes || size == 0u || offset > buffer->size || size > buffer->size - offset) return IM_GPU_INVALID;
    im_gpu *gpu = buffer->gpu;
    if (gpu->lost) return IM_GPU_LOST;
    IM_D3D11_BUFFER_DESC desc = { .ByteWidth = (uint32_t)size, .Usage = IM_D3D11_USAGE_STAGING, .CPUAccessFlags = IM_D3D11_CPU_ACCESS_READ };
    IM_ID3D11Buffer *copy = NULL;
    im_gpu_status status = im_gpu_result(gpu, IM_ID3D11Device_CreateBuffer(gpu->device, &desc, NULL, &copy));
    if (status != IM_GPU_OK) return status;
    if (size == buffer->size) {
        IM_ID3D11DeviceContext_CopyResource(gpu->context, (IM_ID3D11Resource *)copy, (IM_ID3D11Resource *)buffer->buffer);
    } else {
        IM_D3D11_BOX part = { .left = (uint32_t)offset, .right = (uint32_t)(offset + size), .bottom = 1u, .back = 1u };
        IM_ID3D11DeviceContext_CopySubresourceRegion(gpu->context, (IM_ID3D11Resource *)copy, 0u, 0u, 0u, 0u, (IM_ID3D11Resource *)buffer->buffer, 0u, &part);
    }
    IM_D3D11_MAPPED_SUBRESOURCE seen = {0};
    status = im_gpu_result(gpu, IM_ID3D11DeviceContext_Map(gpu->context, (IM_ID3D11Resource *)copy, 0u, IM_D3D11_MAP_READ, 0u, &seen));
    if (status == IM_GPU_OK) {
        memcpy(bytes, seen.pData, size);
        IM_ID3D11DeviceContext_Unmap(gpu->context, (IM_ID3D11Resource *)copy, 0u);
    }
    (void)IM_ID3D11Buffer_Release(copy);
    return status;
}

void im_gpu_buffer_close(im_gpu_buffer *buffer) {
    if (!buffer) return;
    im_gpu_unbind(buffer->gpu);
    (void)IM_ID3D11Buffer_Release(buffer->buffer);
    im_gpu_drop(buffer->gpu);
    im_free(buffer->indices);
    im_free(buffer);
}

/* Textures. A volume is a 3D texture and everything else a 2D one: they differ in making, in one box and in one view. */

static uint32_t level_size(int size, int level) {
    return (uint32_t)size >> level > 0u ? (uint32_t)size >> level : 1u;
}

static im_gpu_status make_resource(im_gpu *gpu, const im_gpu_texture_info *info, bool volume, int levels, bool reading, IM_ID3D11Resource **out) {
    bool depth = info->format == IM_GPU_DEPTH;
    uint32_t bind = depth ? IM_D3D11_BIND_DEPTH_STENCIL : IM_D3D11_BIND_RENDER_TARGET | (info->samples > 1 ? 0u : IM_D3D11_BIND_SHADER_RESOURCE);
    uint32_t usage = reading ? IM_D3D11_USAGE_STAGING : IM_D3D11_USAGE_DEFAULT;
    uint32_t access = reading ? IM_D3D11_CPU_ACCESS_READ : 0u;
    uint32_t more = !reading && levels > 1 ? IM_D3D11_RESOURCE_MISC_GENERATE_MIPS : 0u;
    if (reading) bind = 0u;
    if (volume) {
        IM_D3D11_TEXTURE3D_DESC desc = {
            .Width = (uint32_t)info->width, .Height = (uint32_t)info->height, .Depth = (uint32_t)info->depth, .MipLevels = (uint32_t)levels,
            .Format = im_gpu_dxgi_format(info->format), .Usage = usage, .BindFlags = bind, .CPUAccessFlags = access, .MiscFlags = more,
        };
        return im_gpu_result(gpu, IM_ID3D11Device_CreateTexture3D(gpu->device, &desc, NULL, (IM_ID3D11Texture3D **)out));
    }
    IM_D3D11_TEXTURE2D_DESC desc = {
        .Width = (uint32_t)info->width, .Height = (uint32_t)info->height, .MipLevels = (uint32_t)levels, .ArraySize = 1u,
        .Format = im_gpu_dxgi_format(info->format), .SampleDesc = { .Count = (uint32_t)info->samples },
        .Usage = usage, .BindFlags = bind, .CPUAccessFlags = access, .MiscFlags = more,
    };
    return im_gpu_result(gpu, IM_ID3D11Device_CreateTexture2D(gpu->device, &desc, NULL, (IM_ID3D11Texture2D **)out));
}

static void release_resource(IM_ID3D11Resource *resource, bool volume) {
    if (!resource) return;
    if (volume) (void)IM_ID3D11Texture3D_Release((IM_ID3D11Texture3D *)resource);
    else (void)IM_ID3D11Texture2D_Release((IM_ID3D11Texture2D *)resource);
}

static void free_texture(im_gpu_texture *texture) {
    if (texture->targets) {
        for (int i = 0; i < texture->info.depth; i++) {
            if (texture->targets[i]) (void)IM_ID3D11RenderTargetView_Release(texture->targets[i]);
        }
        im_free(texture->targets);
    }
    if (texture->depth) (void)IM_ID3D11DepthStencilView_Release(texture->depth);
    if (texture->view) (void)IM_ID3D11ShaderResourceView_Release(texture->view);
    release_resource(texture->resource, texture->volume);
    im_free(texture);
}

static im_gpu_status make_texture(im_gpu *gpu, im_gpu_texture *made) {
    const im_gpu_texture_info *info = &made->info;
    if (info->samples > 1) {
        uint32_t qualities = 0u;
        im_gpu_status status = im_gpu_result(gpu, IM_ID3D11Device_CheckMultisampleQualityLevels(gpu->device, im_gpu_dxgi_format(info->format), SAMPLES, &qualities));
        if (status != IM_GPU_OK) return status;
        if (qualities == 0u) return IM_GPU_UNSUPPORTED;
    }
    im_gpu_status status = make_resource(gpu, info, made->volume, made->level_count, false, &made->resource);
    if (status != IM_GPU_OK) return status;
    if (info->format == IM_GPU_DEPTH) return im_gpu_result(gpu, IM_ID3D11Device_CreateDepthStencilView(gpu->device, made->resource, NULL, &made->depth));
    if (info->samples == 1) status = im_gpu_result(gpu, IM_ID3D11Device_CreateShaderResourceView(gpu->device, made->resource, NULL, &made->view));
    for (int i = 0; i < info->depth && status == IM_GPU_OK; i++) {
        IM_D3D11_RENDER_TARGET_VIEW_DESC slice = {
            .Format = im_gpu_dxgi_format(info->format), .ViewDimension = IM_D3D11_RTV_DIMENSION_TEXTURE3D, .Texture3D = { .FirstWSlice = (uint32_t)i, .WSize = 1u },
        };
        status = im_gpu_result(gpu, IM_ID3D11Device_CreateRenderTargetView(gpu->device, made->resource, made->volume ? &slice : NULL, &made->targets[i]));
    }
    return status;
}

im_gpu_status im_gpu_texture_open(im_gpu *gpu, const im_gpu_texture_info *info, im_gpu_texture **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;
    if (!gpu || !info || im_gpu_pixel_size(info->format) == 0u) return IM_GPU_INVALID;
    bool volume = info->depth > 0, depth = info->format == IM_GPU_DEPTH;
    int most = volume ? DEEPEST : WIDEST;
    if (info->width < 1 || info->width > most || info->height < 1 || info->height > most || info->depth < 0 || info->depth > DEEPEST) return IM_GPU_INVALID;
    if (info->samples != 0 && info->samples != 1 && info->samples != SAMPLES) return IM_GPU_INVALID;
    if (info->samples == SAMPLES && (volume || info->levels)) return IM_GPU_INVALID;
    if (depth && (volume || info->levels)) return IM_GPU_INVALID;
    if (gpu->lost) return IM_GPU_LOST;

    im_gpu_texture *made = im_alloc(sizeof *made);
    if (!made) return IM_GPU_NO_MEMORY;
    made->info = *info;
    made->volume = volume;
    if (!volume) made->info.depth = 1;
    if (info->samples == 0) made->info.samples = 1;
    made->level_count = 1;
    if (info->levels) {
        int widest = info->width > info->height ? info->width : info->height;
        if (info->depth > widest) widest = info->depth;
        while (widest >> made->level_count > 0) made->level_count++;
    }
    im_gpu_status status = IM_GPU_NO_MEMORY;
    made->targets = im_alloc((size_t)made->info.depth * sizeof *made->targets);
    if (made->targets) status = make_texture(gpu, made);
    if (status != IM_GPU_OK) {
        free_texture(made);
        return status;
    }
    made->gpu = gpu;
    im_gpu_keep(gpu);
    *out = made;
    /* Windows gives a new texture zeros, but only for what it copies in; a picture that is drawn into starts unknown. */
    static const float nothing[4];
    for (int i = 0; i < made->info.depth; i++) {
        if (made->targets[i]) IM_ID3D11DeviceContext_ClearRenderTargetView(gpu->context, made->targets[i], nothing);
    }
    if (made->depth) IM_ID3D11DeviceContext_ClearDepthStencilView(gpu->context, made->depth, IM_D3D11_CLEAR_DEPTH, 0.0f, 0u);
    if (made->level_count > 1) IM_ID3D11DeviceContext_GenerateMips(gpu->context, made->view);
    return IM_GPU_OK;
}

/* The level and slice are there, and size bytes hold its rows. */
static bool part_is_there(const im_gpu_texture_info *info, int levels, int level, int slice, const void *pixels, size_t size, size_t pitch) {
    if (!pixels || info->samples > 1 || info->format == IM_GPU_DEPTH || level < 0 || level >= levels || slice < 0) return false;
    if ((uint32_t)slice >= level_size(info->depth, level)) return false;
    size_t row = (size_t)level_size(info->width, level) * im_gpu_pixel_size(info->format);
    return im_gpu_rows_fit(row, level_size(info->height, level), size, pitch);
}

im_gpu_status im_gpu_texture_write(im_gpu_texture *texture, int level, int slice, const void *pixels, size_t size, size_t pitch) {
    if (!texture || !part_is_there(&texture->info, texture->level_count, level, slice, pixels, size, pitch)) return IM_GPU_INVALID;
    if (texture->gpu->lost) return IM_GPU_LOST;
    IM_D3D11_BOX box = {
        .front = (uint32_t)slice, .right = level_size(texture->info.width, level), .bottom = level_size(texture->info.height, level), .back = (uint32_t)slice + 1u,
    };
    IM_ID3D11DeviceContext_UpdateSubresource(texture->gpu->context, texture->resource, (uint32_t)level, &box, pixels, (uint32_t)pitch, 0u);
    return IM_GPU_OK;
}

im_gpu_status im_gpu_read_pixels(im_gpu *gpu, IM_ID3D11Resource *from, const im_gpu_texture_info *info, bool volume, int levels, int level, int slice,
                                 void *pixels, size_t size, size_t pitch) {
    if (!part_is_there(info, levels, level, slice, pixels, size, pitch)) return IM_GPU_INVALID;
    if (gpu->lost) return IM_GPU_LOST;
    if (!from) return IM_GPU_FAILED;
    IM_ID3D11Resource *copy = NULL;
    im_gpu_texture_info part = *info; /* Only the picture that is asked for, however large the rest is. */
    part.width = (int)level_size(info->width, level);
    part.height = (int)level_size(info->height, level);
    part.depth = 1;
    im_gpu_status status = make_resource(gpu, &part, volume, 1, true, &copy);
    if (status != IM_GPU_OK) return status;
    if (levels == 1 && info->depth == 1) {
        IM_ID3D11DeviceContext_CopyResource(gpu->context, copy, from);
    } else {
        IM_D3D11_BOX box = { .front = (uint32_t)slice, .right = (uint32_t)part.width, .bottom = (uint32_t)part.height, .back = (uint32_t)slice + 1u };
        IM_ID3D11DeviceContext_CopySubresourceRegion(gpu->context, copy, 0u, 0u, 0u, 0u, from, (uint32_t)level, &box);
    }
    IM_D3D11_MAPPED_SUBRESOURCE seen = {0};
    status = im_gpu_result(gpu, IM_ID3D11DeviceContext_Map(gpu->context, copy, 0u, IM_D3D11_MAP_READ, 0u, &seen));
    if (status == IM_GPU_OK) {
        size_t row = (size_t)part.width * im_gpu_pixel_size(info->format);
        const uint8_t *source = seen.pData;
        for (int y = 0; y < part.height; y++) {
            memcpy((uint8_t *)pixels + (size_t)y * pitch, source + (size_t)y * seen.RowPitch, row);
        }
        IM_ID3D11DeviceContext_Unmap(gpu->context, copy, 0u);
    }
    release_resource(copy, volume);
    return status;
}

im_gpu_status im_gpu_texture_read(im_gpu_texture *texture, int level, int slice, void *pixels, size_t size, size_t pitch) {
    if (!texture) return IM_GPU_INVALID;
    return im_gpu_read_pixels(texture->gpu, texture->resource, &texture->info, texture->volume, texture->level_count, level, slice, pixels, size, pitch);
}

im_gpu_status im_gpu_texture_make_levels(im_gpu_texture *texture) {
    if (!texture || texture->level_count < 2) return IM_GPU_INVALID;
    if (texture->gpu->lost) return IM_GPU_LOST;
    IM_ID3D11DeviceContext_GenerateMips(texture->gpu->context, texture->view);
    return IM_GPU_OK;
}

im_gpu_status im_gpu_texture_resolve(im_gpu_texture *from, im_gpu_texture *to) {
    if (!from || !to || from->gpu != to->gpu || from->info.format == IM_GPU_DEPTH || from->info.format != to->info.format) return IM_GPU_INVALID;
    if (from->info.samples != SAMPLES || to->info.samples != 1 || to->volume) return IM_GPU_INVALID;
    if (from->info.width != to->info.width || from->info.height != to->info.height) return IM_GPU_INVALID;
    if (from->gpu->lost) return IM_GPU_LOST;
    IM_ID3D11DeviceContext_ResolveSubresource(from->gpu->context, to->resource, 0u, from->resource, 0u, im_gpu_dxgi_format(from->info.format));
    return IM_GPU_OK;
}

void im_gpu_texture_close(im_gpu_texture *texture) {
    if (!texture) return;
    im_gpu *gpu = texture->gpu;
    im_gpu_unbind(gpu);
    free_texture(texture);
    im_gpu_drop(gpu);
}

/* Programs. */

static void free_program(im_gpu_program *program) {
    if (program->layout) (void)IM_ID3D11InputLayout_Release(program->layout);
    if (program->pixel) (void)IM_ID3D11PixelShader_Release(program->pixel);
    if (program->vertex) (void)IM_ID3D11VertexShader_Release(program->vertex);
    im_free(program);
}

static bool stride_is_sound(int stride) {
    return stride >= 0 && stride <= MOST_STRIDE && stride % 4 == 0;
}

/* Fills the description of what the vertex shader reads, or returns false for one that leads out of its vertex. */
static bool describe_inputs(const im_gpu_program_info *info, IM_D3D11_INPUT_ELEMENT_DESC *out) {
    static const uint32_t formats[] = { 0u, IM_DXGI_FORMAT_R32_FLOAT, IM_DXGI_FORMAT_R32G32_FLOAT, IM_DXGI_FORMAT_R32G32B32_FLOAT, IM_DXGI_FORMAT_R32G32B32A32_FLOAT, IM_DXGI_FORMAT_R8G8B8A8_UNORM };
    if (info->input_count < 0 || info->input_count > MOST_INPUTS || (info->input_count > 0 && !info->inputs)) return false;
    if (!stride_is_sound(info->vertex_stride) || !stride_is_sound(info->instance_stride)) return false;
    for (int i = 0; i < info->input_count; i++) {
        const im_gpu_input *in = &info->inputs[i];
        if (!in->name || !in->name[0] || in->number < 0 || (int)in->type < IM_GPU_FLOAT || (int)in->type > IM_GPU_COLOR) return false;
        int size = in->type == IM_GPU_COLOR ? 4 : 4 * (int)in->type, stride = in->each_instance ? info->instance_stride : info->vertex_stride;
        if (in->offset < 0 || in->offset % 4 != 0 || in->offset > stride - size) return false;
        out[i] = (IM_D3D11_INPUT_ELEMENT_DESC){
            .SemanticName = in->name, .SemanticIndex = (uint32_t)in->number, .Format = formats[in->type], .InputSlot = in->each_instance ? 1u : 0u,
            .AlignedByteOffset = (uint32_t)in->offset, .InputSlotClass = in->each_instance ? IM_D3D11_INPUT_PER_INSTANCE_DATA : IM_D3D11_INPUT_PER_VERTEX_DATA,
            .InstanceDataStepRate = in->each_instance ? 1u : 0u,
        };
    }
    return true;
}

im_gpu_status im_gpu_program_open(im_gpu *gpu, const im_gpu_program_info *info, im_gpu_program **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;
    IM_D3D11_INPUT_ELEMENT_DESC inputs[MOST_INPUTS];
    if (!gpu || !info || !describe_inputs(info, inputs)) return IM_GPU_INVALID;
    if (!im_gpu_shader_is_sound(info->vertex_shader, info->vertex_shader_size, true) || !im_gpu_shader_is_sound(info->pixel_shader, info->pixel_shader_size, false)) return IM_GPU_INVALID;
    if (info->input_count == 0 && im_gpu_shader_reads_buffers(info->vertex_shader)) return IM_GPU_INVALID;
    if (gpu->lost) return IM_GPU_LOST;

    im_gpu_program *made = im_alloc(sizeof *made);
    if (!made) return IM_GPU_NO_MEMORY;
    im_gpu_status status = im_gpu_result(gpu, IM_ID3D11Device_CreateVertexShader(gpu->device, info->vertex_shader, info->vertex_shader_size, NULL, &made->vertex));
    if (status == IM_GPU_OK) status = im_gpu_result(gpu, IM_ID3D11Device_CreatePixelShader(gpu->device, info->pixel_shader, info->pixel_shader_size, NULL, &made->pixel));
    if (status == IM_GPU_OK && info->input_count > 0) {
        status = im_gpu_result(gpu, IM_ID3D11Device_CreateInputLayout(gpu->device, inputs, (uint32_t)info->input_count, info->vertex_shader, info->vertex_shader_size, &made->layout));
    }
    if (status != IM_GPU_OK) {
        free_program(made);
        return status;
    }
    made->gpu = gpu;
    made->vertex_stride = (uint32_t)info->vertex_stride;
    made->instance_stride = (uint32_t)info->instance_stride;
    im_gpu_keep(gpu);
    *out = made;
    return IM_GPU_OK;
}

void im_gpu_program_close(im_gpu_program *program) {
    if (!program) return;
    im_gpu *gpu = program->gpu;
    im_gpu_unbind(gpu);
    free_program(program);
    im_gpu_drop(gpu);
}
