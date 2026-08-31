"""
Tests for Storyboard Pydantic Models
"""
import pytest
from pydantic import ValidationError
from app.models.storyboard import (
    Storyboard, StoryboardScene, AssetRequirement,
    VisualType, TransitionType, RendererHint
)


def _make_scene(scene_id: int = 1, duration: float = 30.0) -> StoryboardScene:
    return StoryboardScene(
        scene_id=scene_id,
        narration_reference="The sun is a star at the center of our solar system.",
        visual_goal="Show the sun as the center of the solar system.",
        visual_type=VisualType.DIAGRAM,
        visual_description="Animated solar system with the sun at the center.",
        motion="Planets orbit around the sun",
        camera="Wide shot zooming into sun",
        on_screen_text=["THE SUN", "SOLAR SYSTEM"],
        duration=duration,
        transition=TransitionType.CROSSFADE,
        required_assets=[AssetRequirement(
            asset_type="diagram",
            description="Solar system diagram",
            keywords=["solar system", "sun", "planets"]
        )],
        renderer_hint=RendererHint.REMOTION
    )


class TestVisualTypeEnum:
    def test_all_values_accepted(self):
        for vt in VisualType:
            scene = _make_scene()
            scene.visual_type = vt
            assert scene.visual_type == vt

    def test_invalid_value_rejected(self):
        with pytest.raises(ValidationError):
            StoryboardScene(
                scene_id=1,
                narration_reference="...",
                visual_goal="...",
                visual_type="invalid_visual_type",   # not in enum
                visual_description="...",
                motion="...",
                camera="...",
                duration=10.0
            )


class TestTransitionTypeEnum:
    def test_all_values_accepted(self):
        for tt in TransitionType:
            scene = _make_scene()
            scene.transition = tt
            assert scene.transition == tt


class TestRendererHintEnum:
    def test_all_values_accepted(self):
        for rh in RendererHint:
            scene = _make_scene()
            scene.renderer_hint = rh
            assert scene.renderer_hint == rh


class TestAssetRequirement:
    def test_valid_asset(self):
        asset = AssetRequirement(
            asset_type="stock_footage",
            description="A time-lapse of the night sky",
            keywords=["stars", "night sky", "time-lapse"]
        )
        assert asset.asset_type == "stock_footage"
        assert len(asset.keywords) == 3

    def test_empty_keywords_allowed(self):
        asset = AssetRequirement(asset_type="icon", description="A star icon")
        assert asset.keywords == []


class TestStoryboardScene:
    def test_valid_construction(self):
        scene = _make_scene(scene_id=3, duration=45.0)
        assert scene.scene_id == 3
        assert scene.duration == 45.0
        assert scene.visual_type == VisualType.DIAGRAM
        assert scene.transition == TransitionType.CROSSFADE
        assert scene.renderer_hint == RendererHint.REMOTION

    def test_defaults(self):
        scene = StoryboardScene(
            scene_id=1,
            narration_reference="Narration",
            visual_goal="Goal",
            visual_type=VisualType.IMAGE,
            visual_description="A picture",
            motion="Slow pan",
            camera="Wide",
            duration=10.0,
        )
        assert scene.on_screen_text == []
        assert scene.required_assets == []
        assert scene.transition == TransitionType.CUT
        assert scene.renderer_hint == RendererHint.NONE


class TestStoryboard:
    def test_valid_construction(self):
        scene = _make_scene()
        board = Storyboard(scenes=[scene])
        assert len(board.scenes) == 1
        assert board.total_duration == 0.0   # Default — set by agent, not LLM
        assert board.project_id == ""        # Default — set by agent, not LLM

    def test_total_duration_defaults_to_zero(self):
        """total_duration must not be required from LLM output."""
        board = Storyboard(scenes=[_make_scene(duration=25.0)])
        assert board.total_duration == 0.0

    def test_project_id_defaults_to_empty(self):
        """project_id is set by the agent after validation, not by the LLM."""
        board = Storyboard(scenes=[_make_scene()])
        assert board.project_id == ""

    def test_multiple_scenes(self):
        scenes = [_make_scene(scene_id=i, duration=float(i * 10)) for i in range(1, 4)]
        board = Storyboard(scenes=scenes)
        assert len(board.scenes) == 3
