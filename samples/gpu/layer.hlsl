// One layer of samples/gpu/main.c: a picture at a place of the canvas, with an opacity.
cbuffer Layer : register(b0) {
    float4 place;    // Left, top, right and bottom, from -1 to 1 with y up.
    float4 opacity;  // The same number four times.
};
Texture2D picture : register(t0);
SamplerState nearest : register(s0);

struct Point { float4 place : SV_Position; float2 at : TEXCOORD0; };

// The corners 0 to 3 are left top, right top, left bottom and right bottom.
Point vs_layer(uint corner : SV_VertexID) {
    Point p;
    p.at = float2(corner & 1, corner >> 1);
    p.place = float4(lerp(place.xy, place.zw, p.at), 0, 1);
    return p;
}

float4 ps_layer(Point p) : SV_Target {
    return picture.Sample(nearest, p.at) * opacity;
}
