"""
OpenStudio Agentic Core CLI Entrypoint
"""
import sys
import uuid
import logging
import argparse
from typing import Optional

from app.models.project import VideoProjectState, ProjectConfig, ProjectStage
from app.graph.workflow import run_workflow
from app.persistence.sqlite import SQLiteProjectRepository

logging.basicConfig(level=logging.WARNING)


def run_pipeline(
    user_request: str,
    config: Optional[ProjectConfig] = None,
    is_testing: bool = False,
    output_json: bool = False
) -> VideoProjectState:
    if output_json:
        # Suppress logging to stdout when raw JSON is requested
        logging.getLogger().setLevel(logging.ERROR)

    if not output_json:
        print("=" * 48)
        print("OpenStudio Agentic Core")
        print("=" * 48)
        print()
        print("USER")
        print(user_request)
        print()

    project_id = f"proj-{uuid.uuid4().hex[:8]}"
    proj_config = config or ProjectConfig()
    repo = SQLiteProjectRepository(db_path=proj_config.sqlite_db_path)

    state = VideoProjectState(
        project_id=project_id,
        user_request=user_request,
        project_config=proj_config,
        current_stage=ProjectStage.INIT
    )

    repo.save_project(state)

    initial_graph_state = {
        "project_id": project_id,
        "user_request": user_request,
        "state_object": state
    }

    try:
        # Execute workflow through LangGraph
        final_output = run_workflow(
            initial_graph_state,
            is_testing=is_testing
        )
        final_state: VideoProjectState = final_output["state_object"]

        # Save state to repository
        repo.save_project(final_state)
        repo.save_checkpoint(project_id, final_state.current_stage.value, final_state)

        if output_json:
            print(final_state.model_dump_json(indent=2))
            return final_state

        # Print Visual Stage Summaries (Human-Readable)
        print("-" * 48)
        print("SUPERVISOR")
        print(f"Routing Stage Completed -> {final_state.current_stage.value.upper()}")
        print("-" * 48)

        if final_state.research:
            print("RESEARCH AGENT")
            print("Researching completed.")
            print(f"Topic: {final_state.research.topic}")
            print(f"Sources found: {len(final_state.research.sources)}")
            print(f"Facts gathered: {len(final_state.research.facts)}")
            print("-" * 48)

        if final_state.plan:
            print("PLANNING AGENT")
            print("Production plan created.")
            print(f"Objective:           {final_state.plan.objective}")
            print(f"Scenes planned:      {final_state.plan.scene_count}")
            print(f"Target Duration:     {final_state.plan.estimated_duration}s")
            print(f"Target Word Count:   {final_state.plan.target_word_count} words")
            print("-" * 48)

        if final_state.script:
            s = final_state.script
            wpm = s.narration_wpm or 150
            target_mins = (s.target_word_count / wpm) if wpm else 0
            print("SCRIPT AGENT")
            print("Script generation completed.")
            print(f"Scenes written:      {len(s.scenes)}")
            print(f"WPM:                 {wpm}")
            print(f"Target word count:   {s.target_word_count} words ({target_mins:.1f} min)")
            print(f"Actual word count:   {s.total_word_count} words")
            print(f"Actual duration:     {s.total_duration:.1f}s")
            print()
            print("Scene Word Budgets:")
            for sc in s.scenes:
                target_sc = next((p.target_word_count for p in final_state.plan.scenes if p.scene_id == sc.scene_id), 0) if final_state.plan else 0
                status = "PASS" if int(round(target_sc * 0.90)) <= sc.word_count <= int(round(target_sc * 1.10)) else "FAIL"
                print(f"  Scene {sc.scene_id}: Target {target_sc:3d} | Actual {sc.word_count:3d} [{status}]")
            print("-" * 48)


        if final_state.storyboard:
            print("STORYBOARD AGENT")
            print("Storyboard created.")
            print(f"Scenes storyboarded: {len(final_state.storyboard.scenes)}")
            print(f"Total Duration: {final_state.storyboard.total_duration}s")
            print("-" * 48)

        if final_state.current_stage == ProjectStage.FAILED:
            print("WORKFLOW FAILED")
            print("-" * 48)
            if final_state.errors:
                for err in final_state.errors:
                    print(f"Error [{err.agent} - {err.stage}]: {err.message}")
            return final_state

        print("WORKFLOW COMPLETE")
        print("=" * 48)
        print()

        # Render Final Human-Readable Output
        if final_state.script:
            print("FINAL GENERATED SCRIPT")
            print("=" * 48)
            for scene in final_state.script.scenes:
                scene_duration = (scene.word_count / (final_state.script.narration_wpm or 150)) * 60
                print(f"SCENE {scene.scene_id} [{scene_duration:.1f}s] ({scene.word_count} words)")
                print(f"Key Message: {scene.key_message}")
                print(f"Narration:   {scene.narration}")
                if scene.transition_hint:
                    print(f"Transition:  {scene.transition_hint}")
                print("-" * 48)

            if final_state.research and final_state.research.sources:
                print()
                print("RESEARCH SOURCES & EVIDENCE")
                print("-" * 48)
                for src in final_state.research.sources:
                    print(f"- {src.title}: {src.url}")

        if final_state.storyboard:
            print()
            print("STORYBOARD")
            print("=" * 48)
            for scene in final_state.storyboard.scenes:
                print(f"SCENE {scene.scene_id} [{scene.duration}s] — {scene.visual_type.value.upper()}")
                print(f"Goal:        {scene.visual_goal}")
                print(f"Visual:      {scene.visual_description}")
                print(f"Motion:      {scene.motion}")
                if scene.on_screen_text:
                    print(f"On Screen:   {', '.join(scene.on_screen_text)}")
                print(f"Transition:  {scene.transition.value}")
                print(f"Renderer:    {scene.renderer_hint.value}")
                print("-" * 48)

        return final_state

    except Exception as e:
        if output_json:
            sys.stderr.write(f"Workflow execution failed: {e}\n")
            sys.exit(1)
        print("-" * 48)
        print("EXECUTION ERROR")
        print("-" * 48)
        print(f"Workflow execution failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OpenStudio Agentic Core CLI Entrypoint")
    parser.add_argument("user_request", nargs="?", default="Explain how black holes form", help="Topic or prompt for video generation")
    parser.add_argument("--json", action="store_true", help="Output raw JSON to stdout")

    args = parser.parse_args()
    run_pipeline(user_request=args.user_request, output_json=args.json)
