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
uniform vec2 uSize;       // physical pixel dimensions
uniform float uRadius;    // corner radius in physical pixels
uniform float uIntensity; // press glow 0..1
uniform float uDark;      // 0 light, 1 dark
uniform float uClear;     // 0 regular, 1 clear variant
uniform float uDpr;       // device pixel ratio (>= 1.0)
uniform sampler2D uTexture;

out vec4 fragColor;

float sdRoundRect(vec2 p, vec2 halfSize, float r) {
  vec2 q = abs(p) - halfSize + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

vec2 safeTexUv(vec2 p) {
  vec2 clamped = clamp(p, vec2(0.001), vec2(0.999));
#ifdef IMPELLER_TARGET_OPENGLES
  clamped.y = 1.0 - clamped.y;
#endif
  return clamped;
}

void main() {
  vec2 safeSize = max(uSize, vec2(1.0));
  float dpr = max(uDpr, 1.0);
  vec2 frag = FlutterFragCoord().xy;
  vec2 uv = frag / safeSize;
  vec2 centre = safeSize * 0.5;
  vec2 rel = frag - centre;

  // Clamp radius to half the shortest dimension so capsule radii (e.g. 999)
  // never break sdRoundRect.
  float r = clamp(uRadius, 0.0, min(centre.x, centre.y));

  // Signed distance to the rounded-rect edge (negative inside).
  float sd = sdRoundRect(rel, centre, r);
  float depth = max(-sd, 0.0); // physical px inside the glass

  // Lensing: strongest within ~10 logical px of the rim, direction = gradient
  // approximated by the normalized offset from centre, biased to the
  // nearest edge so corners bend diagonally.
  float rimBand = 1.0 - smoothstep(0.0, 10.0 * dpr, depth);
  vec2 dir = normalize(rel / max(centre, vec2(1.0)) + vec2(0.0001));
  float pull = rimBand * rimBand * (4.0 + uIntensity * 1.5) * dpr;
  vec2 offset = dir * pull / safeSize;

  vec4 c;
  c.r = texture(uTexture, safeTexUv(uv - offset * 1.12)).r;
  c.g = texture(uTexture, safeTexUv(uv - offset)).g;
  c.b = texture(uTexture, safeTexUv(uv - offset * 0.88)).b;
  c.a = texture(uTexture, safeTexUv(uv)).a;

  // Regular variant: gentle luminosity adjustment toward legibility.
  float lum = dot(c.rgb, vec3(0.299, 0.587, 0.114));
  float lift = mix(0.06, 0.0, uClear) * (uDark > 0.5 ? -0.35 : 1.0);
  c.rgb += (0.5 - lum) * lift;

  // Specular highlight hugging the top edge, fading down.
  // Always keep edge0 < edge1 in smoothstep (GLSL/Metal UB otherwise).
  float topBand = (1.0 - smoothstep(0.0, 26.0 * dpr, frag.y)) *
                  smoothstep(0.0, 3.0 * dpr, depth);
  float spec = topBand * mix(0.10, 0.06, uDark);
  c.rgb += spec + uIntensity * 0.03;

  // Darkened rim for depth (macOS 27 trait) + bright hairline just inside.
  float rimDark = (1.0 - smoothstep(0.0, 3.0 * dpr, depth)) *
                  mix(0.10, 0.22, uDark);
  float hairline = (1.0 - smoothstep(0.8 * dpr, 1.6 * dpr, depth)) *
                   smoothstep(0.0, 0.8 * dpr, depth);
  c.rgb -= rimDark;
  c.rgb += hairline * mix(0.28, 0.16, uDark);

  c.rgb = clamp(c.rgb, 0.0, 1.0);
  fragColor = c;
}
