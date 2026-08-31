"""
Deterministic Renderer Selection Service

Determines the target rendering engine (Remotion, HyperFrames, Manim, FFmpeg)
for a StoryboardScene based on its visual capabilities and requirements.

This is the deterministic source of truth for actual execution decisions in future stages.
StoryboardScene.renderer_hint is metadata / recommendation only.
"""
from app.models.storyboard import StoryboardScene, VisualType, RendererHint

MATH_KEYWORDS = {
    "math", "mathematical", "equation", "equations", "formula", "formulas",
    "calculus", "geometry", "geometric", "vector", "matrix", "coordinate",
    "transformation", "algorithm visualization", "proof", "theorem"
}

KINETIC_KEYWORDS = {
    "kinetic typography", "kinetic text", "animated text", "text animation",
    "gsap", "html/css motion", "svg animation", "motion text"
}


def select_renderer(scene: StoryboardScene) -> RendererHint:
    """
    Selects the deterministic execution renderer for a StoryboardScene based on capabilities.

    Selection Hierarchy:
    1. MANIM:
       - visual_type is MATHEMATICAL_ANIMATION
       - SCIENTIFIC_ANIMATION or other scenes genuinely requiring mathematics, equations,
         mathematical objects, vectors, coordinate transforms, or formulas.

    2. HYPERFRAMES:
       - visual_type is KINETIC_TYPOGRAPHY
       - Scenes requiring kinetic typography, animated text, GSAP, or HTML/CSS motion graphics.

    3. FFMPEG:
       - Explicit post-processing, transcoding, concatenation, or audio-mixing operations.

    4. REMOTION (Default):
       - General video composition, React-based scenes, charts, infographics, diagrams,
         general scientific graphics, static images, stock video, and b-roll.
    """
    combined_text = " ".join([
        scene.visual_description,
        scene.motion,
        scene.camera,
        " ".join(scene.on_screen_text)
    ]).lower()

    # Rule 1: Mathematical / Scientific Math Visualization -> MANIM
    if scene.visual_type == VisualType.MATHEMATICAL_ANIMATION:
        return RendererHint.MANIM

    if any(kw in combined_text for kw in MATH_KEYWORDS):
        return RendererHint.MANIM

    # Rule 2: Kinetic Typography / Text Motion -> HYPERFRAMES
    if scene.visual_type == VisualType.KINETIC_TYPOGRAPHY:
        return RendererHint.HYPERFRAMES

    if any(kw in combined_text for kw in KINETIC_KEYWORDS):
        return RendererHint.HYPERFRAMES

    # Rule 3: Explicit Post-Processing Only -> FFMPEG
    if scene.renderer_hint == RendererHint.FFMPEG and ("post-processing" in combined_text or "concat" in combined_text):
        return RendererHint.FFMPEG

    # Rule 4: Default Creative Composition Engine -> REMOTION
    return RendererHint.REMOTION
