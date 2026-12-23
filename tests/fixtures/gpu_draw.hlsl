// The shaders of gpu_draw_test.c. Places are -1 to 1 with y up, as Direct3D has them.
cbuffer Numbers : register(b0) { float4 number; };
Texture2D picture : register(t0);
SamplerState between : register(s0);

struct Point { float4 place : SV_Position; float2 at : TEXCOORD0; float4 color : COLOR0; };

// A place and where in the picture it is. The number moves it (xy).
Point vs_plain(float2 place : POSITION0, float2 at : TEXCOORD0) {
    Point p;
    p.place = float4(place + number.xy, 0, 1);
    p.at = at;
    p.color = 1;
    return p;
}

// One of many: each has its own move and colour.
Point vs_many(float2 place : POSITION0, float2 at : TEXCOORD0, float2 moved : TEXCOORD1, float4 color : COLOR0) {
    Point p;
    p.place = float4(place + moved, 0, 1);
    p.at = at;
    p.color = color;
    return p;
}

// Moves up by what the picture has at its place.
Point vs_high(float2 place : POSITION0, float2 at : TEXCOORD0) {
    Point p;
    p.place = float4(place.x, place.y + picture.SampleLevel(between, at, 0).r, 0, 1);
    p.at = at;
    p.color = 1;
    return p;
}

// A place with a depth, and a colour.
Point vs_deep(float3 place : POSITION0, float4 color : COLOR0) {
    Point p;
    p.place = float4(place, 1);
    p.at = 0;
    p.color = color;
    return p;
}

float4 ps_picture(Point p) : SV_Target { return picture.Sample(between, p.at) * number; }
float4 ps_color(Point p) : SV_Target { return p.color; }
