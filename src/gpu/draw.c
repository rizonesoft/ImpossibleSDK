/* Clearing and drawing (D09 T03 §6). A draw says its whole state, so none depends on the one before. */
#include "gpu_state.h"

/* What a target leads to. Without a color it is a canvas whose picture Windows refused. */
typedef struct target_views {
    IM_ID3D11RenderTargetView *color;
    IM_ID3D11DepthStencilView *depth;
    int width, height;
} target_views;

static im_gpu_status find_target(im_gpu *gpu, const im_gpu_target *target, target_views *out) {
    if (!target->canvas == !target->texture || target->slice < 0) return IM_GPU_INVALID;
    int samples = 1;
    if (target->canvas) {
        const im_gpu_canvas *canvas = target->canvas;
        if (canvas->gpu != gpu || target->slice != 0) return IM_GPU_INVALID;
        *out = (target_views){ .color = canvas->target, .width = canvas->width, .height = canvas->height };
    } else {
        const im_gpu_texture *texture = target->texture;
        if (texture->gpu != gpu || texture->info.format == IM_GPU_DEPTH || target->slice >= texture->info.depth) return IM_GPU_INVALID;
        samples = texture->info.samples;
        *out = (target_views){ .color = texture->targets[target->slice], .width = texture->info.width, .height = texture->info.height };
    }
    if (target->depth) {
        const im_gpu_texture *depth = target->depth;
        if (depth->gpu != gpu || depth->info.format != IM_GPU_DEPTH || depth->info.samples != samples) return IM_GPU_INVALID;
        if (depth->info.width != out->width || depth->info.height != out->height) return IM_GPU_INVALID;
        out->depth = depth->depth;
    }
    return IM_GPU_OK;
}

im_gpu_status im_gpu_clear(im_gpu *gpu, const im_gpu_target *target, const float color[4]) {
    if (!gpu || !target) return IM_GPU_INVALID;
    target_views views;
    im_gpu_status status = find_target(gpu, target, &views);
    if (status != IM_GPU_OK) return status;
    if (gpu->lost) return IM_GPU_LOST;
    if (!views.color) return IM_GPU_FAILED;
    if (color) IM_ID3D11DeviceContext_ClearRenderTargetView(gpu->context, views.color, color);
    if (views.depth) IM_ID3D11DeviceContext_ClearDepthStencilView(gpu->context, views.depth, IM_D3D11_CLEAR_DEPTH, 1.0f, 0u);
    return IM_GPU_OK;
}

/* The states are made when a draw first asks for them, and stay with the device. */

static im_gpu_status need_blend(im_gpu *gpu, im_gpu_blend blend) {
    if (gpu->blends[blend]) return IM_GPU_OK;
    IM_D3D11_BLEND_DESC desc = { .AlphaToCoverageEnable = blend == IM_GPU_COVERAGE };
    uint32_t old = blend == IM_GPU_OVER ? IM_D3D11_BLEND_INV_SRC_ALPHA : IM_D3D11_BLEND_ONE;
    desc.RenderTarget[0] = (IM_D3D11_RENDER_TARGET_BLEND_DESC){
        .BlendEnable = blend == IM_GPU_OVER || blend == IM_GPU_ADD,
        .SrcBlend = IM_D3D11_BLEND_ONE, .DestBlend = old, .BlendOp = IM_D3D11_BLEND_OP_ADD,
        .SrcBlendAlpha = IM_D3D11_BLEND_ONE, .DestBlendAlpha = old, .BlendOpAlpha = IM_D3D11_BLEND_OP_ADD,
        .RenderTargetWriteMask = IM_D3D11_COLOR_WRITE_ENABLE_ALL,
    };
    return im_gpu_result(gpu, IM_ID3D11Device_CreateBlendState(gpu->device, &desc, &gpu->blends[blend]));
}

static im_gpu_status need_depth(im_gpu *gpu, im_gpu_depth_use use) {
    if (gpu->depths[use]) return IM_GPU_OK;
    IM_D3D11_DEPTH_STENCILOP_DESC keep = { IM_D3D11_STENCIL_OP_KEEP, IM_D3D11_STENCIL_OP_KEEP, IM_D3D11_STENCIL_OP_KEEP, IM_D3D11_COMPARISON_ALWAYS };
    IM_D3D11_DEPTH_STENCIL_DESC desc = {
        .DepthEnable = use != IM_GPU_NO_DEPTH, .DepthWriteMask = use == IM_GPU_DEPTH_TEST_AND_WRITE ? IM_D3D11_DEPTH_WRITE_MASK_ALL : IM_D3D11_DEPTH_WRITE_MASK_ZERO,
        .DepthFunc = IM_D3D11_COMPARISON_LESS_EQUAL, .FrontFace = keep, .BackFace = keep,
    };
    return im_gpu_result(gpu, IM_ID3D11Device_CreateDepthStencilState(gpu->device, &desc, &gpu->depths[use]));
}

static im_gpu_status need_sampler(im_gpu *gpu, im_gpu_sampling sampling) {
    if (gpu->samplers[sampling]) return IM_GPU_OK;
    bool nearest = sampling == IM_GPU_NEAREST || sampling == IM_GPU_NEAREST_REPEAT, repeat = sampling == IM_GPU_LINEAR_REPEAT || sampling == IM_GPU_NEAREST_REPEAT;
    uint32_t outside = repeat ? IM_D3D11_TEXTURE_ADDRESS_WRAP : IM_D3D11_TEXTURE_ADDRESS_CLAMP;
    IM_D3D11_SAMPLER_DESC desc = {
        .Filter = nearest ? IM_D3D11_FILTER_MIN_MAG_MIP_POINT : IM_D3D11_FILTER_MIN_MAG_MIP_LINEAR,
        .AddressU = outside, .AddressV = outside, .AddressW = outside, .MaxAnisotropy = 1u, .ComparisonFunc = IM_D3D11_COMPARISON_NEVER, .MaxLOD = 1000.0f,
    };
    return im_gpu_result(gpu, IM_ID3D11Device_CreateSamplerState(gpu->device, &desc, &gpu->samplers[sampling]));
}

static im_gpu_status need_raster(im_gpu *gpu) {
    if (gpu->raster) return IM_GPU_OK;
    IM_D3D11_RASTERIZER_DESC desc = {
        .FillMode = IM_D3D11_FILL_SOLID, .CullMode = IM_D3D11_CULL_NONE, .DepthClipEnable = 1, .ScissorEnable = 1, .MultisampleEnable = 1,
    };
    return im_gpu_result(gpu, IM_ID3D11Device_CreateRasterizerState(gpu->device, &desc, &gpu->raster));
}

/* All four numbers 0 are the whole target. Direct3D takes places within 32,767 pixels of the corner. */
static bool find_rect(const im_gpu_rect *rect, const target_views *target, im_gpu_rect *out) {
    enum { FAR = 32767 };
    *out = *rect;
    if (rect->x == 0 && rect->y == 0 && rect->width == 0 && rect->height == 0) {
        *out = (im_gpu_rect){ .width = target->width, .height = target->height };
        return true;
    }
    return rect->x >= -FAR && rect->y >= -FAR && rect->x <= FAR && rect->y <= FAR && rect->width > 0 && rect->height > 0
        && rect->width <= FAR - rect->x && rect->height <= FAR - rect->y;
}

static bool buffer_holds(const im_gpu *gpu, const im_gpu_buffer *buffer, im_gpu_buffer_kind kind, uint64_t bytes) {
    return buffer && buffer->gpu == gpu && buffer->kind == kind && buffer->size >= bytes;
}

/* The greatest index of a range that the buffer holds. A buffer keeps the last ranges, so a shape is searched once. */
static uint32_t greatest_index(im_gpu_buffer *indices, int first, int count, bool wide) {
    for (int i = 0; i < IM_GPU_RANGES; i++) {
        const struct im_gpu_range *known = &indices->ranges[i];
        if (known->count == count && known->first == first && known->wide == wide) return known->greatest;
    }
    uint32_t most = 0u;
    if (wide) {
        const uint32_t *at = (const uint32_t *)indices->indices + first;
        for (int i = 0; i < count; i++) most = at[i] > most ? at[i] : most;
    } else {
        const uint16_t *at = (const uint16_t *)indices->indices + first;
        for (int i = 0; i < count; i++) most = at[i] > most ? at[i] : most;
    }
    indices->ranges[indices->next_range] = (struct im_gpu_range){ .first = first, .count = count, .wide = wide, .greatest = most };
    indices->next_range = (indices->next_range + 1) % IM_GPU_RANGES;
    return most;
}

/* Fills what a stage reads. A texture that the draw writes, that has four samples or that is depth cannot be read. */
static im_gpu_status find_views(im_gpu *gpu, const im_gpu_draw_info *info, const im_gpu_view *views, int count, IM_ID3D11ShaderResourceView **out) {
    for (int i = 0; i < count; i++) {
        const im_gpu_texture *texture = views[i].texture;
        if (!texture) continue;
        if (texture->gpu != gpu || texture == info->target.texture || !texture->view) return IM_GPU_INVALID;
        if ((int)views[i].sampling < 0 || (int)views[i].sampling >= IM_GPU_SAMPLINGS) return IM_GPU_INVALID;
        out[i] = texture->view;
    }
    return IM_GPU_OK;
}

static im_gpu_status need_samplers(im_gpu *gpu, const im_gpu_view *views, int count, IM_ID3D11SamplerState **out) {
    for (int i = 0; i < count; i++) {
        if (!views[i].texture) continue;
        im_gpu_status status = need_sampler(gpu, views[i].sampling);
        if (status != IM_GPU_OK) return status;
        out[i] = gpu->samplers[views[i].sampling];
    }
    return IM_GPU_OK;
}

im_gpu_status im_gpu_draw(im_gpu *gpu, const im_gpu_draw_info *info) {
    if (!gpu || !info || !info->program || info->program->gpu != gpu) return IM_GPU_INVALID;
    target_views target = {0};
    im_gpu_status status = find_target(gpu, &info->target, &target);
    if (status != IM_GPU_OK) return status;

    const im_gpu_program *program = info->program;
    uint32_t index_size = info->wide_indices ? 4u : 2u;
    if (info->first_index < 0 || info->index_count < 1 || info->instance_count < 0) return IM_GPU_INVALID;
    if (!buffer_holds(gpu, info->indices, IM_GPU_INDICES, ((uint64_t)info->first_index + (uint64_t)info->index_count) * index_size)) return IM_GPU_INVALID;
    if (program->vertex_stride) {
        uint64_t vertices = (uint64_t)greatest_index(info->indices, info->first_index, info->index_count, info->wide_indices) + 1u;
        if (!buffer_holds(gpu, info->vertices, IM_GPU_VERTICES, vertices * program->vertex_stride)) return IM_GPU_INVALID;
    }
    if (program->instance_stride && (info->instance_count == 0
            || !buffer_holds(gpu, info->instances, IM_GPU_VERTICES, (uint64_t)info->instance_count * program->instance_stride))) return IM_GPU_INVALID;
    if (info->vertex_constants && !buffer_holds(gpu, info->vertex_constants, IM_GPU_CONSTANTS, 0u)) return IM_GPU_INVALID;
    if (info->pixel_constants && !buffer_holds(gpu, info->pixel_constants, IM_GPU_CONSTANTS, 0u)) return IM_GPU_INVALID;
    if ((int)info->blend < 0 || (int)info->blend >= IM_GPU_BLENDS || (int)info->depth < 0 || (int)info->depth >= IM_GPU_DEPTHS) return IM_GPU_INVALID;
    if (info->depth != IM_GPU_NO_DEPTH && !target.depth) return IM_GPU_INVALID;
    im_gpu_rect place, clip;
    if (!find_rect(&info->viewport, &target, &place) || !find_rect(&info->clip, &target, &clip)) return IM_GPU_INVALID;
    IM_ID3D11ShaderResourceView *vertex_views[IM_GPU_VERTEX_VIEWS] = {0}, *pixel_views[IM_GPU_PIXEL_VIEWS] = {0};
    IM_ID3D11SamplerState *vertex_samplers[IM_GPU_VERTEX_VIEWS] = {0}, *pixel_samplers[IM_GPU_PIXEL_VIEWS] = {0};
    status = find_views(gpu, info, info->vertex_views, IM_GPU_VERTEX_VIEWS, vertex_views);
    if (status == IM_GPU_OK) status = find_views(gpu, info, info->pixel_views, IM_GPU_PIXEL_VIEWS, pixel_views);

    if (status != IM_GPU_OK) return status;

    /* Everything of the caller is sound: from here on Direct3D is asked. */
    if (gpu->lost) return IM_GPU_LOST;
    if (!target.color) return IM_GPU_FAILED;
    status = need_blend(gpu, info->blend);
    if (status == IM_GPU_OK) status = need_depth(gpu, info->depth);
    if (status == IM_GPU_OK) status = need_raster(gpu);
    if (status == IM_GPU_OK) status = need_samplers(gpu, info->vertex_views, IM_GPU_VERTEX_VIEWS, vertex_samplers);
    if (status == IM_GPU_OK) status = need_samplers(gpu, info->pixel_views, IM_GPU_PIXEL_VIEWS, pixel_samplers);
    if (status != IM_GPU_OK) return status;

    IM_ID3D11DeviceContext *to = gpu->context;
    gpu->bound = true;
    /* The target first: Direct3D takes a texture away from the shaders when it becomes one, and the other way round. */
    IM_ID3D11DeviceContext_OMSetRenderTargets(to, 1u, &target.color, target.depth);
    IM_ID3D11DeviceContext_OMSetBlendState(to, gpu->blends[info->blend], NULL, 0xffffffffu);
    IM_ID3D11DeviceContext_OMSetDepthStencilState(to, gpu->depths[info->depth], 0u);
    IM_ID3D11DeviceContext_RSSetState(to, gpu->raster);
    IM_D3D11_VIEWPORT viewport = { (float)place.x, (float)place.y, (float)place.width, (float)place.height, 0.0f, 1.0f };
    IM_ID3D11DeviceContext_RSSetViewports(to, 1u, &viewport);
    IM_D3D_RECT scissor = { clip.x, clip.y, clip.x + clip.width, clip.y + clip.height };
    IM_ID3D11DeviceContext_RSSetScissorRects(to, 1u, &scissor);

    IM_ID3D11Buffer *buffers[2] = { program->vertex_stride ? info->vertices->buffer : NULL, program->instance_stride ? info->instances->buffer : NULL };
    const uint32_t strides[2] = { program->vertex_stride, program->instance_stride }, starts[2] = {0};
    IM_ID3D11DeviceContext_IASetInputLayout(to, program->layout);
    IM_ID3D11DeviceContext_IASetVertexBuffers(to, 0u, 2u, buffers, strides, starts);
    IM_ID3D11DeviceContext_IASetIndexBuffer(to, info->indices->buffer, info->wide_indices ? IM_DXGI_FORMAT_R32_UINT : IM_DXGI_FORMAT_R16_UINT, 0u);
    IM_ID3D11DeviceContext_IASetPrimitiveTopology(to, IM_D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);

    IM_ID3D11Buffer *vertex_constants = info->vertex_constants ? info->vertex_constants->buffer : NULL;
    IM_ID3D11Buffer *pixel_constants = info->pixel_constants ? info->pixel_constants->buffer : NULL;
    IM_ID3D11DeviceContext_VSSetShader(to, program->vertex, NULL, 0u);
    IM_ID3D11DeviceContext_VSSetConstantBuffers(to, 0u, 1u, &vertex_constants);
    IM_ID3D11DeviceContext_VSSetShaderResources(to, 0u, IM_GPU_VERTEX_VIEWS, vertex_views);
    IM_ID3D11DeviceContext_VSSetSamplers(to, 0u, IM_GPU_VERTEX_VIEWS, vertex_samplers);
    IM_ID3D11DeviceContext_PSSetShader(to, program->pixel, NULL, 0u);
    IM_ID3D11DeviceContext_PSSetConstantBuffers(to, 0u, 1u, &pixel_constants);
    IM_ID3D11DeviceContext_PSSetShaderResources(to, 0u, IM_GPU_PIXEL_VIEWS, pixel_views);
    IM_ID3D11DeviceContext_PSSetSamplers(to, 0u, IM_GPU_PIXEL_VIEWS, pixel_samplers);

    if (info->instance_count == 0) IM_ID3D11DeviceContext_DrawIndexed(to, (uint32_t)info->index_count, (uint32_t)info->first_index, 0);
    else IM_ID3D11DeviceContext_DrawIndexedInstanced(to, (uint32_t)info->index_count, (uint32_t)info->instance_count, (uint32_t)info->first_index, 0, 0u);
    return IM_GPU_OK;
}
