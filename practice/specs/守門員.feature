# language: zh-TW
# 守門員（.claude/hooks/guard.py）在 AI 每次改檔案、執行指令之前先看一眼：
# 動到規格或自動關卡，就跳出確認視窗，由你決定。
# 守門員自己出狀況時，要「先擋下來問你」，不可以「當作沒事放行」。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 守門員：AI 要動規格或關卡時，一定先問人
  會讓測試或覆蓋率失效的設定檔，也算關卡；守門員出錯或跑不起來時，不可以放行。
  事前：指令只要提到規格或關卡，除非確定只是看檔案、跑測試、提交，一律先問。
  事後：每個動作做完，規格或關卡檔案有新增、修改、刪除，就馬上提醒。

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
      | uv run --no-project python tools/report.py report.json --junit report.xml --coverage 100 |
      | uv run --group dev pytest tests/test_規格_守門員.py                          |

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

  場景: 指令刪掉了規格，做完馬上提醒
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時刪掉了「specs/a.feature」
    那麼 守門員提醒「刪掉了：specs/a.feature」

  場景: 指令新增了測試設定檔，做完馬上提醒
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時新增了「tests/conftest.py」
    那麼 守門員提醒「新增了：tests/conftest.py」

  場景: 只改到一般程式檔，不打擾
    假設 專案裡有「specs/a.feature」和「app/main.py」
    當 AI 執行一個指令，執行時改了「app/main.py」
    那麼 守門員沒有提醒
