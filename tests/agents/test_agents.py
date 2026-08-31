"""
Tests for Individual Specialized Agents
"""
from app.models.project import VideoProjectState, ProjectConfig, ProjectStage
from app.models.research import ResearchResult, ResearchFact, ResearchSource
from app.models.planning import VideoPlan, ScenePlan

from app.agents.supervisor import SupervisorAgent
from app.agents.researcher import ResearchAgent
from app.agents.planner import PlanningAgent
from app.agents.script_writer import ScriptAgent

def test_supervisor_deterministic_routing():
    state = VideoProjectState(project_id="p1", user_request="Explain quantum computing")
    sup = SupervisorAgent()

    # Stage INIT -> RESEARCH
    next_stage = sup.determine_next_stage(state)
    assert next_stage == ProjectStage.RESEARCH

    # Add mock research -> PLANNING
    state.research = ResearchResult(topic="Quantum", summary="...")
    next_stage = sup.determine_next_stage(state)
    assert next_stage == ProjectStage.PLANNING

    # Add mock plan -> SCRIPT
    state.plan = VideoPlan(objective="...", target_audience="...", estimated_duration=60, narrative_structure="...", scene_count=1)
    next_stage = sup.determine_next_stage(state)
    assert next_stage == ProjectStage.SCRIPT

    # Add mock script -> STORYBOARD (Phase 2)
    from app.models.script import Script, ScriptScene
    state.script = Script(
        scenes=[ScriptScene(scene_id=1, narration="n", key_message="k", emphasis="e")],
    )
    next_stage = sup.determine_next_stage(state)
    assert next_stage == ProjectStage.STORYBOARD

    # Add mock storyboard -> COMPLETED
    from app.models.storyboard import Storyboard, StoryboardScene, VisualType, TransitionType, RendererHint
    state.storyboard = Storyboard(scenes=[
        StoryboardScene(scene_id=1, narration_reference="n", visual_goal="g",
                        visual_type=VisualType.DIAGRAM, visual_description="d",
                        motion="m", camera="c", duration=60.0)
    ])
    next_stage = sup.determine_next_stage(state)
    assert next_stage == ProjectStage.COMPLETED


def test_research_agent_execution():
    state = VideoProjectState(project_id="p2", user_request="Explain supernovas")
    agent = ResearchAgent()
    updated = agent.execute(state, is_testing=True)

    assert updated.current_stage == ProjectStage.RESEARCH
    assert updated.research is not None
    assert isinstance(updated.research, ResearchResult)
    assert len(updated.execution_metadata) == 1
    assert updated.execution_metadata[0].status == "SUCCESS"

def test_planning_agent_execution():
    state = VideoProjectState(
        project_id="p3",
        user_request="Explain gravity",
        research=ResearchResult(
            topic="Gravity",
            summary="Gravity is a fundamental interaction.",
            facts=[ResearchFact(claim="Objects attract each other", sources=["Gravity Wiki"])]
        )
    )

    agent = PlanningAgent()
    updated = agent.execute(state, is_testing=True)

    assert updated.current_stage == ProjectStage.PLANNING
    assert updated.plan is not None
    assert isinstance(updated.plan, VideoPlan)

def test_script_agent_execution():
    state = VideoProjectState(
        project_id="p4",
        user_request="Explain photosynthesis",
        research=ResearchResult(
            topic="Photosynthesis",
            summary="Plants turn light into energy.",
            facts=[ResearchFact(claim="Chlorophyll absorbs sunlight", sources=["Bio Wiki"])]
        ),
        plan=VideoPlan(
            objective="Explain light reaction",
            target_audience="Students",
            estimated_duration=60.0,
            narrative_structure="Intro",
            scene_count=1,
            scenes=[ScenePlan(scene_id=1, purpose="Hook", estimated_duration=60.0, visual_goal="Show leaf", narration_goal="Intro photosynthesis")]

        )
    )

    agent = ScriptAgent()
    updated = agent.execute(state, is_testing=True)

    assert updated.current_stage == ProjectStage.SCRIPT
    assert updated.script is not None
    assert len(updated.script.scenes) >= 1
    assert updated.script.total_word_count >= 0
    assert updated.script.total_duration >= 0
