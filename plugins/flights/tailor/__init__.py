"""tailor: finds a job this project's agents keep repeating and measures a cheaper way of doing it against the standard agent, on
past runs of that job. `python3 -I -B {plugin}/tailor VERB ROOT …`; __main__.py lists the verbs.

A lane is a job that repeats; a job one past run of it; an arm one way of doing it, `standard` or a tailored one; a set one
pass of an arm over the jobs. Practice jobs are for whoever writes the arm; held ones are read by nobody before the verdict.

- __main__.py: the verbs.
- lane.py: a lane's settings, where its folders stand, what its results rest on, and the file defining an agent type.
- mine.py: `mine`, which jobs repeat and what they cost.
- jobs.py: `jobs`, past runs cut into jobs with the state they started from.
- rewind.py: one past run taken back to its start.
- agent_run.py: one recorded run: its brief, how it ended, what it changed.
- trees.py: the repositories of a project and the commit each stood at.
- replay.py: `replay`, the runs of an arm: what is due, one run from copy to result, the report.
- arm.py: one arm's command in the sandbox, and the check's.
- cache.py: one bare copy of each repository the runs read; every copy borrows its objects.
- prepare.py: a job's private copy of the project, its remotes local, an arm laid over it.
- sandbox.py: the bubblewrap call around everything a replay runs, and the config folder claude gets in it.
- space.py: the disk: whether the copies fit, what a failed practice run keeps, every copy removed, a killed replay's too.
- quiet.py: every hook but the replay's own, taken out of what a run reads.
- plugins.py: the folder Claude Code reads each installed plugin from, and the config folder.
- relay.py: the chat that starts the agent once, and what became of the agent.
- relay_hook.py: the hook in that chat, a script of its own: it puts the recorded brief in and refuses every other call.
- results.py: the jobs and results on disk, read back; what a run cost.
- verdict.py: `verdict` and `status`.
"""
