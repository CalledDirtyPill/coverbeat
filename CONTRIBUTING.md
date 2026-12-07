# Contributing · 参与

Templates are the most welcome kind of contribution. 最欢迎的是新模板。

**The easy way · 简单的办法**: make a template with `coverbeat template-copy`, use it, then `coverbeat share <id>` (or just ask your agent to
share it). It checks the template, shows you what will become public, and opens the pull request.
用 `coverbeat template-copy` 做好模板后，运行 `coverbeat share <模板名>`，或者直接让 Agent 帮你分享。它会先检查、给你看会公开哪些内容，然后提交。

**By hand · 手动**: put the JSON in `coverbeat/templates/` and a picture in `docs/templates/`. Templates that bring shaders or Python
([how](skill/coverbeat/references/extending.md)) also go this way: shaders in `coverbeat/shaders/`, renderers in `coverbeat/renderers/`, named in
`coverbeat/registry.py`. Code is read more carefully than settings.

Before a pull request, run `coverbeat selftest` and `python tests/test_edges.py`.

A template should · 模板需要

- keep the artwork complete and the lyrics readable · 封面完整、歌词清楚
- be the same on every render: no clock, no unseeded randomness · 每次渲染结果一致
- keep strobing below about 8 Hz · 频闪不超过约 8 Hz
- contain nothing you have no right to publish: no songs, covers, lyrics or fonts · 不带没有授权的歌曲、封面、歌词、字体

Contributions are under the [Apache License 2.0](LICENSE). 贡献内容按 Apache 2.0 授权。

Tested on another system than Windows with an NVIDIA card? An issue with your `coverbeat doctor` output, good or bad, helps a lot (it shows
folder names: take out what is private). 在其他系统或显卡上试过？不管成没成，都欢迎开 issue 说一声（贴之前删掉路径里的个人信息）。
