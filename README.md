<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./profile/hero-dark.svg" />
    <img alt="Hi, I'm Adooooooo — 大学生 · 全栈开发 · AI 与游戏爱好者" src="./profile/hero-light.svg" />
  </picture>
</p>

<p align="center">
  <sub>动画 · 游戏 · 音乐 · 一切都是兴趣使然</sub>
</p>

## GitHub 概览

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./profile/overview-dark.svg" />
    <img alt="近一年贡献与提交、星标、公开仓库、关注者及公开仓库语言构成" src="./profile/overview-light.svg" />
  </picture>
</p>

## 贡献热力图

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./profile/contrib-dark.svg" />
    <img alt="过去一年的贡献热力图" src="./profile/contrib-light.svg" />
  </picture>
</p>

## 编码节奏

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./profile/rhythm-dark.svg" />
    <img alt="最近 52 周按星期与小时统计的提交时间分布" src="./profile/rhythm-light.svg" />
  </picture>
</p>

## 技术栈

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./profile/stack-dark.svg" />
    <img alt="技术栈：语言、前端、数据与工具" src="./profile/stack-light.svg" />
  </picture>
</p>

<!--
维护说明（这段注释不会出现在个人主页上）

页面由 5 张自动生成的 SVG 卡片组成，数据全部来自 GitHub GraphQL API：
- hero：名字与简介
- overview：近一年贡献 / 提交、星标、公开仓库、关注者，公开仓库语言构成
- contrib：过去一年贡献日历（今天带描边）
- rhythm：最近 52 周「星期 × 小时（UTC+8）」提交时间分布
- stack：技术栈分组与图标（图标路径固化在 .github/scripts/icons.json）

自动更新
- 工作流：.github/workflows/update-stats.yml，每 12 小时运行一次（UTC 00:20 / 12:20）
- 手动刷新：Actions → Update profile stats → Run workflow
- 本地试跑：设置 GH_TOKEN 后执行
  - Windows：python .github/scripts/generate_profile.py
  - Linux / macOS：python3 .github/scripts/generate_profile.py

私有仓库的提交
- 推荐在 GitHub → Settings → Public profile → Contributions 打开
  「Include private contributions on my profile」。打开后公开贡献日历本身就会包含匿名的私有贡献，
  工作流只用内置 GITHUB_TOKEN 即可，不需要维护任何 PAT。
- 不开这个开关时，可在仓库 Secrets 配置 PAT_TOKEN（需要能读取名下私有仓库：
  classic PAT 勾选 repo + read:user；或 fine-grained PAT 对全部仓库授予 Contents: Read、Metadata: Read）。
- PAT_TOKEN 失效时脚本仍会用公开数据刷新图表，并在 Actions 日志里给出 warning，不会停在旧图。
-->
