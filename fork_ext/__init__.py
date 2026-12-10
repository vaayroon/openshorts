"""Extensions that live only in this fork.

Everything here is fork-owned code. Upstream files call into it through a
handful of one- or two-line hooks marked with ``# fork:`` so a rebase onto
upstream touches as few of their lines as possible. ``docs/fork-extensions.md``
lists every hook.
"""
