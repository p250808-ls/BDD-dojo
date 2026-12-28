# language: zh-TW
# 守門員（.claude/hooks/guard.py）在 AI 每次改檔案、執行指令之前先看一眼：
# 動到規格或自動關卡，就跳出確認視窗，由你決定。
# 守門員自己出狀況時，要「先擋下來問你」，不可以「當作沒事放行」。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 守門員：AI 要動規格或關卡時，一定先問人
  會讓測試或覆蓋率失效的設定檔，也算關卡；守門員出錯或跑不起來時，不可以放行。
  事前：指令只要提到規格或關卡，或會動到放著規格、關卡的資料夾，除非確定只是看檔案、跑測試、提交，一律先問。
  事後：每個動作做完，規格或關卡檔案有新增、修改、刪除，就馬上提醒。
  兩個動作之間被改了（例如背景指令、失敗的指令），下一個動作開始前就先問。

  場景: 一般的程式檔照常放行
    當 AI 要寫入「practice/ledger/parser.py」
    那麼 守門員放行

  場景大綱: 新增或修改會影響測試或覆蓋率的設定檔，要先問人
    當 AI 要寫入「<檔案>」
    那麼 守門員要求確認

    例子:
      | 檔案                       |
      | practice/.coveragerc       |
      | practice/pytest.ini        |
      | practice/.pytest.ini       |
      | practice/setup.cfg         |
      | practice/tox.ini           |
      | practice/conftest.py       |
      | practice/tests/conftest.py |

  場景大綱: 用指令改這些設定檔，也要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                      |
      | echo "[run]" > practice/.coveragerc       |
      | cp /tmp/x.py practice/tests/conftest.py   |

  場景大綱: 新增或修改資安檢查的設定檔，要先問人
    當 AI 要寫入「<檔案>」
    那麼 守門員要求確認

    例子:
      | 檔案                       |
      | practice/tools/security.py |
      | security-accept.toml       |
      | .githooks/pre-commit       |
      | .gitleaks.toml             |
      | .gitleaksignore            |
      | zizmor.yml                 |
      | practice/tools/clean_error.py |

  場景大綱: 用指令改資安檢查的設定檔，也要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                    |
      | echo "x" > security-accept.toml         |
      | rm .githooks/pre-commit                 |
      | cp /tmp/x.py practice/tools/security.py |
      | cp /tmp/x.py practice/tools/clean_error.py |

  場景大綱: 守門員看不懂收到的資料時，先問人
    當 守門員收到「<資料>」
    那麼 守門員要求確認

    例子:
      | 資料          |
      | 這不是 JSON   |
      | []            |
      | {"tool_input": 1} |

  場景大綱: 電腦沒有裝 uv、守門員跑不起來時，擋下動作
    假設 這台電腦沒有裝 uv
    當 照「<設定檔>」的設定，AI 要寫入「practice/specs/新增一筆支出.feature」
    那麼 動作被擋下

    例子:
      | 設定檔                                 |
      | .claude/settings.json                  |
      | starter/project/.claude/settings.json  |

  # ---- 事前：指令只要提到規格或關卡，除非確定只是看檔案、跑測試，一律先問 ----

  場景大綱: 用各種指令改規格或關卡，都要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                                                   |
      | python -c "open('specs/a.feature','w').write('')"                      |
      | uv run python -c "import pathlib; pathlib.Path('specs/a.feature').write_text('')" |
      | perl -pi -e 's/a/b/' specs/a.feature                                   |
      | awk -i inplace '{print}' specs/a.feature                               |
      | dd if=x.txt of=specs/a.feature                                         |
      | rsync x.txt specs/a.feature                                            |
      | tar -xf old.tar specs/a.feature                                        |
      | echo x > SPECS/A.FEATURE                                               |
      | cd .claude && echo x > settings.json                                   |
      | cd practice/tools && sed -i s/a/b/ report.py                           |
      | cd practice/tools && sed -i s/a/b/ spec_mutation.py                    |
      | cat specs/a.feature && python fix.py                                   |
      | bash -c "echo x > specs/a.feature"                                     |

  場景大綱: 一次改掉整個資料夾的 git 指令，要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                    |
      | git reset --hard        |
      | git stash               |
      | git checkout -- .       |
      | git restore practice    |
      | git apply fix.patch     |
      | git clean -fd           |

  場景: 用 PowerShell 改規格，也要先問人
    當 AI 要用 PowerShell 執行指令「Set-Content specs/a.feature x」
    那麼 守門員要求確認

  場景: 檔名大小寫不同、用反斜線寫路徑，一樣要先問人
    當 AI 要寫入「.Claude\hooks\guard.py」
    那麼 守門員要求確認

  場景: 設計檔放在更深的資料夾，一樣要先問人
    當 AI 要寫入「ux/流程/設計.json」
    那麼 守門員要求確認

  場景大綱: 只是看檔案、跑測試、提交的指令，照常放行
    當 AI 要執行指令「<指令>」
    那麼 守門員放行

    例子:
      | 指令                                                                         |
      | cat practice/specs/新增一筆支出.feature                                      |
      | grep -n 場景 practice/specs/新增一筆支出.feature 2>&1                        |
      | head -5 .github/workflows/ci.yml > /dev/null                                 |
      | ls -la .claude                                                               |
      | git diff -- '*.feature'                                                      |
      | git log --oneline -- CLAUDE.md                                               |
      | git add practice/specs/守門員.feature                                        |
      | git commit -m "新增 守門員.feature 的場景"                                   |
      | git switch -c fix.feature-chain                                              |
      | git switch -c feat/新功能 origin/main                                        |
      | uv run --no-project python tools/report.py report.json --junit report.xml --coverage 100 |
      | uv run --group dev pytest tests/test_規格_守門員.py                          |

  # ---- 事前：沒寫出完整檔名，也要認得出來 ----

  場景大綱: 不寫出完整檔名、改整個資料夾，或用 git 換回舊版，也要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                                                          |
      | sed -i s/a/b/ practice/specs/*.feat*                                          |
      | rm -rf practice/specs                                                         |
      | mv practice/specs /tmp/舊規格                                                 |
      | find practice/specs -name '*' -delete                                         |
      | git rm -r practice/specs                                                      |
      | cd practice/specs && sed -i s/a/b/ *                                          |
      | f=feature; echo x > practice/specs/a.$f                                       |
      | python3 -c "import os; os.remove('practice/specs/新增一筆支出.fea' + 'ture')" |
      | git checkout HEAD~3 practice                                                  |
      | git read-tree -u --reset HEAD~3                                               |
      | git revert HEAD                                                               |
      | git cherry-pick abc1234                                                       |
      | git checkout -f 其他分支                                                      |
      | git --work-tree . stash                                                       |
      | ls practice/specs \| xargs rm                                                 |
      | cd practice/specs && ls \| xargs rm                                           |
      | find practice/specs -type f \| xargs sed -i s/1/2/                            |
      | find practice/specs -type f -print0 \| xargs -0 rm                            |
      | git ls-files practice/specs \| xargs rm                                       |
      | printf '%s\\n' practice/specs/* \| xargs rm                                   |
      | grep -rl 場景 practice/specs \| xargs sed -i s/1/2/                             |
      | find practice/specs -type f \| while read -r f; do sed -i s/1/2/ "$f"; done   |
      | for f in $(ls practice/specs); do rm "practice/specs/$f"; done                |
      | rm $(find practice/specs -type f)                                             |
      | ls practice/specs \| parallel rm                                              |
      | find practice/specs -type f \| sh -c 'xargs rm'                               |
      | ls practice/specs \| sed 's/^/rm practice\\/specs\\//' \| sh                  |
      | ls practice/specs \| while read f; do rm "practice/specs/$f"; done            |
      | cd practice/specs && ls \| while read f; do rm "$f"; done                     |
      | while read f; do rm "$f"; done < <(ls practice/specs)                         |
      | cd practice/specs && for f in $(ls); do rm "$f"; done                         |
      | rm `ls -d practice/specs/*`                                                   |
      | find practice/specs -type f -exec rm {} +                                     |

  場景大綱: 用大小寫不同的寫法、上層資料夾或變數指到規格或關卡，也要先問人
    # Windows、macOS 的檔名不分大小寫：.CLAUDE 就是 .claude
    # 上層資料夾（..）或 $PWD 會整個包住專案，裡面的規格和關卡都會被動到
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                                    |
      | rm -rf .CLAUDE                                          |
      | mv Practice/Specs /tmp/舊規格                           |
      | cd practice && rm -rf ..                                |
      | cd practice/specs && rm -rf ../..                       |
      | rm -rf "$PWD"                                           |
      | rm -rf ${PWD}/practice                                  |
      | cd practice && uv run --group dev pytest --basetemp=..  |
      | rm -rf ..                                               |
      | uv run --group dev pytest --basetemp=..                 |
      | rm -rf /                                                |
      | rm -rf /*                                               |

  場景大綱: 跑測試時把結果檔寫到規格或關卡上，要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                                                      |
      | pytest --junitxml=practice/specs/新增一筆支出.feature                     |
      | cd practice && uv run --group dev pytest --cov-report=json:pyproject.toml |
      | uv run --group dev pytest --cucumberjson=CLAUDE.md                        |
      | python3 -m pytest --junitxml=.github/workflows/ci.yml                     |
      | cd practice && uv run --group dev python tools/spec_mutation.py --out tools/report.py |
      | cd practice && uv run --group dev pytest --basetemp=specs                 |

  場景大綱: AI 要自己合併 PR，要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                                    |
      | gh pr merge 41 --merge                                  |
      | gh api -X PUT repos/p250808-ls/BDD-dojo/pulls/41/merge  |

  場景大綱: 平常開發會做的動作，照常放行
    當 AI 要執行指令「<指令>」
    那麼 守門員放行

    例子:
      | 指令                                                                                                                              |
      | cd practice && uv run --group dev pytest --cov --cov-report=json:coverage.json --cucumberjson=report.json --junitxml=report.xml |
      | cd practice && uv run --group dev --group mutation mutmut run                                                                    |
      | cd practice && uv run --group e2e pytest e2e                                                                                     |
      | cd practice && uv run --no-project python tools/report.py report.json --junit report.xml --coverage-json coverage.json            |
      | cd practice && uv run --group dev python tools/spec_mutation.py --out spec-mutation.json                                         |
      | cat practice/specs/新增一筆支出.feature                                                                                          |
      | grep -rn 場景 practice/specs                                                                                                     |
      | ls practice/specs                                                                                                                |
      | git diff -- practice/specs                                                                                                       |
      | sed -i s/舊的字/新的字/ site/assets/app.js                                                                                       |
      | echo "新的頁面" > site/新頁面.html                                                                                               |
      | rm -rf practice/mutants practice/.pytest_cache                                                                                   |
      | git switch main                                                                                                                  |
      | git pull origin main                                                                                                             |
      | ls practice/specs \| wc -l                                                                                                       |
      | grep -rn 場景 practice/specs \| head -20                                                                                           |
      | find practice/specs -name '*.feature' \| wc -l                                                                                   |
      | git ls-files practice/specs \| head                                                                                              |
      | grep -rl 場景 practice/specs \| xargs grep -c 假設                                                                                   |
      | for f in practice/specs/*.feature; do echo "$f"; done                                                                            |

  場景大綱: 改網站程式，照常放行
    當 AI 要寫入「<檔案>」
    那麼 守門員放行

    例子:
      | 檔案                |
      | site/assets/app.js  |
      | site/index.html     |

  場景: 很長的指令把改規格的部分藏在最後面，確認說明也要寫出來
    當 AI 要執行一個很長的指令，最後才寫入「specs/a.feature」
    那麼 守門員要求確認
    而且 確認說明寫出「specs/a.feature」
    而且 確認說明寫出「指令太長」

  場景大綱: 每個人自己放寬的權限設定，不會被提交到 git
    那麼 「<資料夾>」裡的「.claude/settings.local.json」會被 git 忽略

    例子:
      | 資料夾          |
      | .               |
      | starter/project |

  # ---- 事後：每個動作做完，檢查規格和關卡檔案有沒有被改過 ----

  場景: 指令偷偷改了規格，做完馬上提醒
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時改了「specs/a.feature」
    那麼 守門員提醒「改了：specs/a.feature」
    而且 守門員提醒「要不要還原」

  場景: 指令刪掉了規格，做完馬上提醒
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時刪掉了「specs/a.feature」
    那麼 守門員提醒「刪掉了：specs/a.feature」
    而且 守門員提醒「要不要還原」

  場景: 指令新增了測試設定檔，做完馬上提醒
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時新增了「tests/conftest.py」
    那麼 守門員提醒「新增了：tests/conftest.py」
    而且 守門員提醒「要不要還原」

  場景: 只改到一般程式檔，不打擾
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時改了「app/main.py」
    那麼 守門員沒有提醒

  場景: 規格變異測試的暫存複本（spec-mutants/ 底下）出現規格檔，不打擾
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時新增了「spec-mutants/w0/specs/a.feature」
    那麼 守門員沒有提醒

  # ---- 兩個動作之間被改了：下一個動作開始前就先問 ----

  場景: 規格在兩個動作之間被改了（例如背景指令），下一個動作開始前就要先問人
    假設 專案裡有「specs/a.feature」和「app/main.py」
    而且 AI 執行完一個指令，沒有動到規格
    當 「specs/a.feature」在兩個動作之間被改了
    而且 AI 要開始下一個動作
    那麼 守門員要求確認
    而且 確認說明寫出「specs/a.feature」
    而且 確認說明寫出「這些檔案在上一個動作之後被改了（可能是你自己改的）」
    而且 確認說明沒有寫「AI 想」

  場景: 指令執行失敗、沒有做事後檢查，但途中刪掉了規格，下一個動作開始前就要先問人
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，途中刪掉了「specs/a.feature」，但指令失敗、沒有做事後檢查
    而且 AI 要開始下一個動作
    那麼 守門員要求確認
    而且 確認說明寫出「specs/a.feature」
    而且 確認說明寫出「這些檔案在上一個動作之後被改了（可能是你自己改的）」
    而且 確認說明沒有寫「AI 想」

  場景: 兩個動作之間有規格被改了，這次要做的動作本身沒問題時，確認說明要講清楚只是為了前面的修改
    假設 專案裡有「specs/a.feature」和「app/main.py」
    而且 AI 執行完一個指令，沒有動到規格
    當 「specs/a.feature」在兩個動作之間被改了
    而且 AI 要執行指令「git switch -c feat/新功能 origin/main」
    那麼 守門員要求確認
    而且 確認說明寫出「specs/a.feature」
    而且 確認說明寫出「AI 這次要做的動作本身不用確認」

  場景: 兩個動作之間沒有人動到規格，下一個動作照常放行
    假設 專案裡有「specs/a.feature」和「app/main.py」
    而且 AI 執行完一個指令，沒有動到規格
    當 AI 要開始下一個動作
    那麼 守門員放行
