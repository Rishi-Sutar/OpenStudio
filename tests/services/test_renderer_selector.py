"""
Unit tests for deterministic capability-based renderer selector (app.services.renderer_selector)
"""
import pytest
from app.models.storyboard import StoryboardScene, VisualType, RendererHint
from app.services.renderer_selector import select_renderer


def test_kinetic_typography_selects_hyperframes():
    """Kinetic typography visual type must select HyperFrames."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Learn More about AI",
        visual_goal="Display bold dynamic entrance text",
        visual_type=VisualType.KINETIC_TYPOGRAPHY,
        visual_description="Animated text saying 'Learn More' with dynamic entrance",
        motion="Kinetic typography animated text entrance",
        camera="Static",
        on_screen_text=["Learn More"],
        duration=5.0,
        renderer_hint=RendererHint.HYPERFRAMES
    )
    assert select_renderer(scene) == RendererHint.HYPERFRAMES


def test_mathematical_animation_selects_manim():
    """Mathematical animation visual type must select Manim."""
    scene = StoryboardScene(
        scene_id=2,
        narration_reference="Matrix transformations in 3D space",
        visual_goal="Show matrix coordinate transformation",
        visual_type=VisualType.MATHEMATICAL_ANIMATION,
        visual_description="Visualize transformation of a matrix using animated coordinate axes",
        motion="Smooth geometric transformation",
        camera="3D orbit",
        duration=10.0,
        renderer_hint=RendererHint.MANIM
    )
    assert select_renderer(scene) == RendererHint.MANIM


def test_scientific_animation_with_equations_selects_manim():
    """Scientific animation containing equations and mathematical vectors selects Manim."""
    scene = StoryboardScene(
        scene_id=3,
        narration_reference="Gravitational collapse of a massive star",
        visual_goal="Demonstrate gravitational equations and vectors",
        visual_type=VisualType.SCIENTIFIC_ANIMATION,
        visual_description="Show gravitational collapse of a star using equations and mathematical vectors",
        motion="Vector field collapse along equation formulas",
        camera="Zoom into singularity",
        duration=12.0,
        renderer_hint=RendererHint.MANIM
    )
    assert select_renderer(scene) == RendererHint.MANIM


def test_general_scientific_graphics_selects_remotion():
    """General scientific graphic without equations/math selects Remotion."""
    scene = StoryboardScene(
        scene_id=4,
        narration_reference="Structure of a human cell",
        visual_goal="Show cell organelles",
        visual_type=VisualType.SCIENTIFIC_ANIMATION,
        visual_description="Clean 2D scientific infographic showing cell nucleus and mitochondria",
        motion="Subtle pulse on organelles",
        camera="Static view",
        duration=8.0,
        renderer_hint=RendererHint.REMOTION
    )
    assert select_renderer(scene) == RendererHint.REMOTION


def test_general_diagram_selects_remotion():
    """Kubernetes request flow diagram selects Remotion (not Manim)."""
    scene = StoryboardScene(
        scene_id=5,
        narration_reference="Kubernetes cluster architecture",
        visual_goal="Show microservices interaction",
        visual_type=VisualType.DIAGRAM,
        visual_description="Show a Kubernetes architecture with animated request flow",
        motion="Animated packet path across nodes",
        camera="Overview",
        duration=15.0,
        renderer_hint=RendererHint.REMOTION
    )
    assert select_renderer(scene) == RendererHint.REMOTION


def test_general_chart_selects_remotion():
    """Bar chart visual selects Remotion."""
    scene = StoryboardScene(
        scene_id=6,
        narration_reference="AI adoption growth",
        visual_goal="Display adoption trends",
        visual_type=VisualType.CHART,
        visual_description="Animated bar chart showing AI adoption over time",
        motion="Bars growing vertically",
        camera="Fixed frontal",
        duration=7.0,
        renderer_hint=RendererHint.REMOTION
    )
    assert select_renderer(scene) == RendererHint.REMOTION


def test_stock_video_selects_remotion():
    """Stock video footage selects Remotion."""
    scene = StoryboardScene(
        scene_id=7,
        narration_reference="Space exploration",
        visual_goal="Show galaxy footage",
        visual_type=VisualType.STOCK_VIDEO,
        visual_description="NASA footage of a galaxy",
        motion="Slow pan",
        camera="Wide shot",
        duration=6.0,
        renderer_hint=RendererHint.REMOTION
    )
    assert select_renderer(scene) == RendererHint.REMOTION


def test_static_image_selects_remotion():
    """Static image with subtle zoom selects Remotion."""
    scene = StoryboardScene(
        scene_id=8,
        narration_reference="Modern server infrastructure",
        visual_goal="Display data center",
        visual_type=VisualType.IMAGE,
        visual_description="Static photograph of a data center with a subtle zoom",
        motion="Ken Burns zoom in",
        camera="Slow zoom",
        duration=5.0,
        renderer_hint=RendererHint.REMOTION
    )
    assert select_renderer(scene) == RendererHint.REMOTION


def test_creative_scene_never_selects_ffmpeg_without_post_processing():
    """Normal creative scenes default to Remotion or HyperFrames/Manim, never FFmpeg."""
    scene = StoryboardScene(
        scene_id=9,
        narration_reference="Intro text",
        visual_goal="Display title",
        visual_type=VisualType.IMAGE,
        visual_description="Title slide graphic",
        motion="Fade in",
        camera="Static",
        duration=4.0,
        renderer_hint=RendererHint.NONE
    )
    selected = select_renderer(scene)
    assert selected != RendererHint.FFMPEG
    assert selected == RendererHint.REMOTION


def test_renderer_hint_is_metadata_only():
    """Verify that renderer_hint is a suggestion and select_renderer derives the true execution engine."""
    # Even if renderer_hint was set to MANIM by LLM for a generic diagram, select_renderer decides REMOTION
    scene = StoryboardScene(
        scene_id=10,
        narration_reference="System architecture overview",
        visual_goal="Show cloud architecture",
        visual_type=VisualType.DIAGRAM,
        visual_description="Cloud network diagram with client connecting to load balancer",
        motion="Data packets moving",
        camera="Overview",
        duration=10.0,
        renderer_hint=RendererHint.MANIM  # LLM suggestion
    )
    assert scene.renderer_hint == RendererHint.MANIM
    # Deterministic selector is the source of truth for execution
    assert select_renderer(scene) == RendererHint.REMOTION
