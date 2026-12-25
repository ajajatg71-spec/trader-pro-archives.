# R120-A — inventory correction note

The first R120-A scanner output was treated as provisional. Review identified two parser defects: test-only decorators were counted as application routes, and Pydantic BaseModel classes were mixed with SQLAlchemy table candidates. The v2 scanner excludes test paths from production findings, extracts SQLAlchemy table names and foreign-key references, and records include_router/add_api_route mounts for manual prefix resolution.

The first v2 CI attempt exposed an AST handling defect for annotated relationship attributes (AnnAssign versus Assign). That defect has been corrected before the next validation run.

Acceptance requires a green rerun with the updated workflow, a reviewed inventory artifact, and a source snapshot that excludes environment files, databases, test trees, keys, and certificates. No application behavior has been modified.
