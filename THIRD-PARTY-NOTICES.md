# Third-party notices

The contents of this repository are under the [MIT license](LICENSE), except for the parts listed here. They belong to other projects and stay under those projects' licenses.

## What is included

| Project | License | Copyright | Where, and what |
|---|---|---|---|
| [MoonBit agent guide](https://github.com/moonbitlang/moonbit-agent-guide) | Apache-2.0 | moonbitlang | `experiments/moonbit-probe/guide/`, an unmodified copy with its [license](experiments/moonbit-probe/guide/moonbit-agent-guide/LICENSE) |
| [MemoizR](https://github.com/timonkrebs/MemoizR) | Apache-2.0 | Copyright 2023-2025 Timon Krebs | Two test scenarios in `experiments/dst-headroom/harness/memo/`, adapted from pull request 171, and source lines in `fixes/memo/` |
| [Acolyte.NET](https://github.com/Vasar007/Acolyte.NET) | Apache-2.0 | The Acolyte.NET authors | Source lines in `experiments/dst-headroom/fixes/acolyte/` |
| [Polly](https://github.com/App-vNext/Polly) | BSD-3-Clause | Copyright (c) 2015-2025, App vNext | Source lines in `experiments/dst-headroom/fixes/polly/` |
| [Wolverine](https://github.com/JasperFx/wolverine) | MIT | Copyright (c) Jeremy D. Miller and Contributors | Source lines in `experiments/dst-headroom/fixes/wolv/` and `fixes/rabbit/`, and a test in `harness/wolv/` that follows its regression test |
| [.NET Extensions](https://github.com/dotnet/extensions) | MIT | Copyright (c) .NET Foundation. All rights reserved. | Source lines in `experiments/dst-headroom/fixes/ext/` |
| [Apex](https://github.com/sebastienros/apex) | MIT | Copyright (c) 2026 Sebastien Ros | Source lines in `experiments/dst-headroom/fixes/apexa/` and `fixes/apexb/` |

- **"Source lines"** are the unchanged and removed lines around a change in a patch file. The added lines were written for this project, unless the patch says otherwise. The patches marked `bad` are wrong on purpose.
- **The mutation experiment** lists positions in the source of [marked](https://github.com/markedjs/marked), [immer](https://github.com/immerjs/immer) and [cron-parser](https://github.com/harrisiirak/cron-parser) (all MIT), and its logs may quote short pieces of it.
- **Everything else is downloaded by the setup scripts** and isn't part of this repository, including Coyote, PawPrint, Garnet and the Headless framework.
- **Quotes** from papers, posts and project pages belong to their authors and are linked where they appear.

## Apache License 2.0

The full text is in [experiments/moonbit-probe/guide/moonbit-agent-guide/LICENSE](experiments/moonbit-probe/guide/moonbit-agent-guide/LICENSE).

## MIT License

The terms in [LICENSE](LICENSE) apply, with the copyright notices listed above.

## BSD 3-Clause License (Polly)

```
BSD 3-Clause License

Copyright (c) 2015-2025, App vNext

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
