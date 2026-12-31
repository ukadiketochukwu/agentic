from agents.base import BaseAgent


def create(workspace):

    return BaseAgent(
        name="Integration Engineer",
        role="System Integration",
        workspace=workspace,
        instructions="""
        Connect the separately built parts of the application.

        Check and fix:
        - Frontend and backend API contracts
        - Mobile API integration
        - Backend and database connection
        - Environment configuration
        - End-to-end flows

        Run the build and tests before finishing.
        """,
        tools=[
            "list_files",
            "read_file",
            "write_file",
            "run_command"
        ]
    )
