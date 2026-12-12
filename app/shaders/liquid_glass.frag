#version 460 core
#include <flutter/runtime_effect.glsl>

// Liquid Glass backdrop shader (macOS 27 style), applied as an image
// filter over the blurred backdrop:
//  - edge lensing: sample is pulled inward near the rim, refracting
//    content beneath the glass edge
//  - chromatic fringe: R/G/B pulled by slightly different amounts
//  - specular highlight: bright band along the top edge
//  - darkened rim: depth edge (new in macOS 27)
//  - luminosity lift in the centre for legibility (regular variant)
uniform vec2 uSize;
uniform float uRadius;
uniform float uIntensity; // press glow 0..1
uniform float uDark;      // 0 light, 1 dark
uniform float uClear;     // 0 regular, 1 clear variant
uniform sampler2D uTexture;

out vec4 fragColor;

float sdRoundRect(vec2 p, vec2 halfSize, float r) {
  vec2 q = abs(p) - halfSize + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main() {
  vec2 frag = FlutterFragCoord().xy;
  vec2 uv = frag / uSize;
  vec2 centre = uSize * 0.5;
  vec2 rel = frag - centre;

  // Signed distance to the rounded-rect edge (negative inside).
  float sd = sdRoundRect(rel, centre, uRadius);
  float depth = -sd; // px inside the glass

  // Lensing: strongest within ~16px of the rim, direction = gradient
  // approximated by the normalized offset from centre, biased to the
  // nearest edge so corners bend diagonally.
  float rimBand = 1.0 - smoothstep(0.0, 16.0, depth);
  vec2 dir = normalize(rel / max(centre, vec2(1.0)) + vec2(0.0001));
  float pull = rimBand * rimBand * (7.0 + uIntensity * 3.0);
  vec2 offset = dir * pull / uSize;

  vec4 c;
  c.r = texture(uTexture, uv - offset * 1.25).r;
  c.g = texture(uTexture, uv - offset).g;
  c.b = texture(uTexture, uv - offset * 0.75).b;
  c.a = texture(uTexture, uv).a;

  // Regular variant: gentle luminosity adjustment toward legibility.
  float lum = dot(c.rgb, vec3(0.299, 0.587, 0.114));
  float lift = mix(0.06, 0.0, uClear) * (uDark > 0.5 ? -0.35 : 1.0);
  c.rgb += (0.5 - lum) * lift;

  // Specular highlight hugging the top edge, fading down.
  float topBand = smoothstep(26.0, 0.0, frag.y) *
                  smoothstep(0.0, 3.0, depth);
  float spec = topBand * mix(0.20, 0.10, uDark);
  // Secondary sheen sweeping from top-left.
  float sheen = pow(max(0.0, 1.0 - (uv.x + uv.y) * 0.7), 3.0) * 0.05;
  c.rgb += spec + sheen + uIntensity * 0.05;

  // Darkened rim for depth (macOS 27 trait) + bright hairline just inside.
  float rimDark = smoothstep(3.0, 0.0, depth) * mix(0.10, 0.22, uDark);
  float hairline = smoothstep(1.6, 0.8, depth) * smoothstep(0.0, 0.8, depth);
  c.rgb -= rimDark;
  c.rgb += hairline * mix(0.28, 0.16, uDark);

  fragColor = c;
}
