# Agents

This repo is one agent skill, `skills/image-to-font`, in the [Agent Skills](https://agentskills.io)
format. Nothing in it depends on a particular agent.

- **To make a font from an image**, read `skills/image-to-font/SKILL.md` and follow it. Paths in it are
  relative to that folder; it reads the files in `references/` when a step points to them.
- **To change the skill**, the instructions are `SKILL.md` and `references/*.md`; the code is
  `skills/image-to-font/scripts/` (`itf.py`, the command, and `foundry/`, its stages). Keep the
  instructions free of any one agent's tool names: say "open the image", not the name of a tool.
- **Tests:** `uv run --with pytest --with pillow --with numpy --with pyyaml --with "fonttools[ufo]" --with ufoLib2 --with skia-pathops --with svgelements pytest`
- `.claude-plugin/` only packages the skill for Claude Code's plugin marketplace. Other agents ignore it.
- Not published to npm or PyPI.
