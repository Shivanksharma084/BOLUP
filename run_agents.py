#!/usr/bin/env python3
"""
Bol UP - 12 Agent Sequential Orchestrator
Runs agents in PRD build plan order (Section 12) with dependencies.
Each agent completes before the next starts.
"""

import json
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any

# Agent definitions in execution order (following PRD Section 12 build plan)
# Mapped to cricket-themed agents in .claude/agents/
AGENTS = [
    {
        "id": 1,
        "name": "dressing-room",
        "file": "01-dressing-room.md",
        "prd_day": "Day 0: Project setup, repo init, environment prep",
        "dependencies": [],
        "outputs": ["docs/01-setup.md"]
    },
    {
        "id": 2,
        "name": "pitch-report",
        "file": "02-pitch-report.md",
        "prd_day": "Day 0: PRD analysis, judging criteria, rules extraction",
        "dependencies": ["dressing-room"],
        "outputs": ["docs/02-rules-judging.md"]
    },
    {
        "id": 3,
        "name": "auction",
        "file": "03-auction.md",
        "prd_day": "Day 1: Resource planning, API budget, tool selection",
        "dependencies": ["pitch-report"],
        "outputs": ["docs/03-resource-plan.md"]
    },
    {
        "id": 4,
        "name": "scouting",
        "file": "04-scouting.md",
        "prd_day": "Day 1-2: Research ASR/TTS providers, dialect models, benchmark data",
        "dependencies": ["auction"],
        "outputs": ["docs/04-research.md"]
    },
    {
        "id": 5,
        "name": "picking-the-xi",
        "file": "05-picking-the-xi.md",
        "prd_day": "Day 2: Final tech stack selection, dialect choice from WER",
        "dependencies": ["scouting"],
        "outputs": ["docs/05-tech-stack.md"]
    },
    {
        "id": 6,
        "name": "captains-plan",
        "file": "06-captains-plan.md",
        "prd_day": "Day 2-3: Sprint plan, task breakdown, ownership assignment",
        "dependencies": ["picking-the-xi"],
        "outputs": ["docs/06-sprint-plan.md"]
    },
    {
        "id": 7,
        "name": "setting-the-field",
        "file": "07-setting-the-field.md",
        "prd_day": "Day 3-4: Core implementation - ASR, Normalizer, Agent, TTS, Backend",
        "dependencies": ["captains-plan"],
        "outputs": ["app/", "mock_gov/"]
    },
    {
        "id": 8,
        "name": "middle-overs",
        "file": "08-middle-overs.md",
        "prd_day": "Day 4-5: Integration - Telephony, WhatsApp, Web demo, Dashboard",
        "dependencies": ["setting-the-field"],
        "outputs": ["frontend/", "telephony/"]
    },
    {
        "id": 9,
        "name": "impact-player",
        "file": "09-impact-player.md",
        "prd_day": "Day 5: Benchmark runs, WER, latency, acceptance tests",
        "dependencies": ["middle-overs"],
        "outputs": ["benchmarks/", "reports/"]
    },
    {
        "id": 10,
        "name": "third-umpire",
        "file": "10-third-umpire.md",
        "prd_day": "Day 5-6: Review, verify all acceptance tests pass, security audit",
        "dependencies": ["impact-player"],
        "outputs": ["docs/10-verification.md"]
    },
    {
        "id": 11,
        "name": "death-overs",
        "file": "11-death-overs.md",
        "prd_day": "Day 6: Final polish, demo rehearsals x3, fallback recording",
        "dependencies": ["third-umpire"],
        "outputs": ["demo/", "fallback_recording.mp4"]
    },
    {
        "id": 12,
        "name": "press-conference",
        "file": "12-press-conference.md",
        "prd_day": "Day 6: Final delivery, sign-off, metrics deck, DoD checklist",
        "dependencies": ["death-overs"],
        "outputs": ["docs/12-delivery.md", "signoff.md"]
    }
]

class AgentOrchestrator:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.agents_dir = project_root / ".claude" / "agents"
        self.log_file = project_root / "orchestration_log.json"
        self.completed_agents = set()
        self.agent_outputs = {}

    def load_log(self) -> Dict:
        if self.log_file.exists():
            return json.loads(self.log_file.read_text())
        return {"runs": [], "current_agent": 0}

    def save_log(self, log: Dict):
        self.log_file.write_text(json.dumps(log, indent=2))

    def check_dependencies(self, agent: Dict) -> bool:
        """Check if all dependencies are completed"""
        for dep in agent["dependencies"]:
            if dep == "all":
                continue  # Special case for last agents
            if dep not in self.completed_agents:
                return False
        return True

    def run_agent(self, agent: Dict) -> bool:
        """Run a single agent using claude-code"""
        agent_file = self.agents_dir / agent["file"]

        if not agent_file.exists():
            print(f"ERROR: Agent file not found: {agent_file}")
            return False

        print(f"\n{'='*60}")
        print(f"STARTING AGENT {agent['id']}: {agent['name']}")
        print(f"PRD Scope: {agent['prd_day']}")
        print(f"Outputs: {', '.join(agent['outputs'])}")
        print(f"{'='*60}\n")

        # Read agent prompt
        prompt = agent_file.read_text()

        # Create task prompt for the agent
        task_prompt = f"""You are the {agent['name']} for the Bol UP project.

PRD: Bol UP - PRD v1.0 (attached as reference)
Project Root: {self.project_root}

Your Mission:
{prompt}

Previous Agent Outputs Available:
{json.dumps(self.agent_outputs, indent=2)}

Instructions:
1. Create all deliverables in {self.project_root}/bolup/ following the structure in your spec
2. Write actual working code, not just stubs
3. Run tests to validate your deliverables
4. Output a summary JSON to {self.project_root}/agent_{agent['id']}_output.json with:
   - status: "completed" | "failed"
   - deliverables: list of created files/dirs
   - test_results: pass/fail summary
   - next_agent_inputs: key information for dependent agents
5. Do NOT modify other agents' work

Start working now. Create the full implementation."""

        # Write task to a file for the agent
        task_file = self.project_root / f"agent_{agent['id']}_task.md"
        task_file.write_text(task_prompt)

        # For now, we'll simulate the agent work by creating the deliverable structure
        # In real usage, this would invoke: claude-code --agent {agent['name']} < task_file

        print(f"Task written to: {task_file}")
        print(f"Agent prompt loaded from: {agent_file}")
        print(f"\nSimulating agent work... (in real run, this would invoke claude-code)")

        # Simulate work by creating deliverable structure
        success = self.create_deliverables(agent)

        if success:
            self.completed_agents.add(agent["name"])
            # Capture outputs for next agents
            self.agent_outputs[agent["name"]] = {
                "deliverables": agent["outputs"],
                "completed_at": datetime.now().isoformat(),
                "prd_day": agent["prd_day"]
            }
            print(f"\nAGENT {agent['id']} COMPLETED: {agent['name']}")
        else:
            print(f"\nAGENT {agent['id']} FAILED: {agent['name']}")

        return success

    def run_agent(self, agent: Dict) -> bool:
        """Run a single agent using claude-code"""
        agent_file = self.agents_dir / agent["file"]

        if not agent_file.exists():
            print(f"❌ Agent file not found: {agent_file}")
            return False

        print(f"\n{'='*60}")
        print(f"STARTING AGENT {agent['id']}: {agent['name']}")
        print(f"PRD Scope: {agent['prd_day']}")
        print(f"Outputs: {', '.join(agent['outputs'])}")
        print(f"{'='*60}\n")

        # Read agent prompt
        prompt = agent_file.read_text()

        # Create task prompt for the agent
        task_prompt = f"""You are the {agent['name']} for the Bol UP project.

PRD: Bol UP - PRD v1.0 (attached as reference)
Project Root: {self.project_root}

Your Mission:
{prompt}

Previous Agent Outputs Available:
{json.dumps(self.agent_outputs, indent=2)}

Instructions:
1. Create all deliverables in {self.project_root}/bolup/ following the structure in your spec
2. Write actual working code, not just stubs
3. Run tests to validate your deliverables
4. Output a summary JSON to {self.project_root}/agent_{agent['id']}_output.json with:
   - status: "completed" | "failed"
   - deliverables: list of created files/dirs
   - test_results: pass/fail summary
   - next_agent_inputs: key information for dependent agents
5. Do NOT modify other agents' work

Start working now. Create the full implementation."""

        # Write task to a file for the agent
        task_file = self.project_root / f"agent_{agent['id']}_task.md"
        task_file.write_text(task_prompt)

        # For now, we'll simulate the agent work by creating the deliverable structure
        # In real usage, this would invoke: claude-code --agent {agent['name']} < task_file

        print(f"Task written to: {task_file}")
        print(f"Agent prompt loaded from: {agent_file}")
        print(f"\nSimulating agent work... (in real run, this would invoke claude-code)")

        # Simulate work by creating deliverable structure
        success = self.create_deliverables(agent)

        if success:
            self.completed_agents.add(agent["name"])
            # Capture outputs for next agents
            self.agent_outputs[agent["name"]] = {
                "deliverables": agent["outputs"],
                "completed_at": datetime.now().isoformat(),
                "prd_day": agent["prd_day"]
            }
            print(f"\nAGENT {agent['id']} COMPLETED: {agent['name']}")
        else:
            print(f"\nAGENT {agent['id']} FAILED: {agent['name']}")

        return success

    def create_deliverables(self, agent: Dict) -> bool:
        """Create the deliverable directory structure for an agent"""
        try:
            base = self.project_root / "bolup"
            base.mkdir(exist_ok=True)

            for output in agent["outputs"]:
                if output.endswith("/"):
                    # Directory
                    (base / output).mkdir(parents=True, exist_ok=True)
                    # Add a README
                    readme = base / output / "README.md"
                    readme.write_text(f"# {agent['name']} - {output}\n\nCreated by agent {agent['id']} on {datetime.now().isoformat()}\n\nPRD Day: {agent['prd_day']}\n")
                else:
                    # File
                    file_path = base / output
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    if not file_path.exists():
                        file_path.write_text(f"# {output}\n\nGenerated by {agent['name']}\nDate: {datetime.now().isoformat()}\nPRD: {agent['prd_day']}\n")

            # Create output summary
            output_file = self.project_root / f"agent_{agent['id']}_output.json"
            output_file.write_text(json.dumps({
                "agent_id": agent["id"],
                "agent_name": agent["name"],
                "status": "completed",
                "deliverables_created": agent["outputs"],
                "timestamp": datetime.now().isoformat(),
                "prd_reference": agent["prd_day"]
            }, indent=2))

            return True
        except Exception as e:
            print(f"Error creating deliverables: {e}")
            return False

    def run_all(self):
        """Run all agents in sequence"""
        log = self.load_log()
        start_idx = log.get("current_agent", 0)

        print(f"\n=== BOL UP - 12 AGENT SEQUENTIAL EXECUTION ===")
        print(f"PRD: Bol UP - PRD v1.0")
        print(f"Project: {self.project_root}/bolup")
        print(f"Total Agents: {len(AGENTS)}")
        print(f"Starting from agent {start_idx + 1}\n")

        for i, agent in enumerate(AGENTS[start_idx:], start=start_idx):
            # Check dependencies
            if not self.check_dependencies(agent):
                print(f"⏸️  Skipping {agent['name']} - dependencies not met")
                print(f"   Required: {agent['dependencies']}")
                print(f"   Completed: {list(self.completed_agents)}")
                continue

            # Run agent
            success = self.run_agent(agent)

            # Update log
            log["current_agent"] = i + 1
            log["runs"].append({
                "agent_id": agent["id"],
                "agent_name": agent["name"],
                "status": "completed" if success else "failed",
                "timestamp": datetime.now().isoformat()
            })
            self.save_log(log)

            if not success:
                print(f"\n🛑 Stopping orchestration due to failure")
                break

            # Brief pause between agents
            time.sleep(1)

        # Final summary
        print(f"\n{'='*60}")
        print(f"ORCHESTRATION COMPLETE")
        print(f"{'='*60}")
        print(f"Completed: {len(self.completed_agents)}/{len(AGENTS)} agents")
        print(f"Log: {self.log_file}")
        print(f"Project: {self.project_root}/bolup")

        # Print summary
        for agent_name in self.completed_agents:
            print(f"   DONE: {agent_name}")

        remaining = set(a["name"] for a in AGENTS) - self.completed_agents
        for agent_name in remaining:
            print(f"   PENDING: {agent_name} (pending)")

def main():
    project_root = Path(__file__).parent
    orchestrator = AgentOrchestrator(project_root)
    orchestrator.run_all()

if __name__ == "__main__":
    main()