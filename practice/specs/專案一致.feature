# language: zh-TW
# 同一件事寫在好幾個地方時，很容易改了一處、忘了另一處。
# 這裡的場景讓電腦每次都幫你對一次。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 專案裡寫在好幾處的東西要保持一致
  給 AI 的規則、起手包的副本，跟實際的專案要對得起來。

  場景: CLAUDE.md 提到的檔案都真的存在
    當 讀出「CLAUDE.md」提到的檔案
    那麼 每個檔案都真的存在

  場景大綱: 起手包的副本和主程式一模一樣
    那麼 「<副本>」和「<主程式>」的內容一模一樣

    例子:
      | 副本                                    | 主程式                   |
      | starter/project/tools/report.py         | practice/tools/report.py |
      | starter/project/.claude/hooks/guard.py  | .claude/hooks/guard.py   |
      | starter/project/tools/spec_mutation.py  | practice/tools/spec_mutation.py |
      | starter/project/.claude/hooks/test_lock.py | .claude/hooks/test_lock.py |
      | starter/project/.claude/hooks/shared.py | .claude/hooks/shared.py  |
      | starter/project/.claude/hooks/explain.py | .claude/hooks/explain.py |
      | starter/project/tools/security.py       | practice/tools/security.py |
      | starter/project/tools/clean_error.py    | practice/tools/clean_error.py |

  場景: 簡報裡的範例報表，場景數跟規格裡實際的場景數一樣
    當 數出「practice/specs」、「practice/solutions」和「practice/ecommerce_security」裡一共有幾個場景
    那麼 簡報範例報表寫的場景數跟它一樣

  場景: 中文報表和守門員，對「哪些是規格、哪些是自動關卡」的判斷一模一樣
    當 拿專案裡的每一個檔案，分別問守門員和中文報表
    那麼 兩邊判斷是規格的檔案一樣，判斷是自動關卡的檔案也一樣

  場景大綱: 守門員認定是自動關卡的檔案，Claude Code 的先問規則也都會先問
    當 拿「<專案>」裡的每一個檔案問守門員
    那麼 守門員認定是自動關卡的檔案，「<設定檔>」的先問規則都會先問

    例子:
      | 專案            | 設定檔                                 |
      | .               | .claude/settings.json                  |
      | starter/project | starter/project/.claude/settings.json  |

  場景大綱: CI 把這次改到的所有檔案交給報表，不先自己篩選
    那麼 「<CI 設定>」把這次改到的所有檔案交給報表，沒有先只挑 .feature 或用自己的規則篩選

    例子:
      | CI 設定                                   |
      | .github/workflows/ci.yml                  |
      | starter/project/.github/workflows/ci.yml  |

  場景大綱: CI 會跑規格變異測試，結果一定交給報表
    那麼 「<CI 設定>」有跑規格變異測試，並把結果交給報表
    而且 「<CI 設定>」裡的規格變異測試出錯時，報表照樣會跑

    例子:
      | CI 設定                                   |
      | .github/workflows/ci.yml                  |
      | starter/project/.github/workflows/ci.yml  |

  場景大綱: 規格變異測試的結果檔和暫存資料夾，不會被提交到 git
    那麼 只看「<資料夾>」自己的 .gitignore，「<檔案>」也會被 git 忽略

    例子:
      | 資料夾          | 檔案                     |
      | .               | spec-mutation.json       |
      | .               | spec-mutants/            |
      | starter/project | spec-mutation.json       |
      | starter/project | spec-mutants/            |

  場景: 起手包不會把放金鑰的 .env 提交到 git
    那麼 只看「starter/project」自己的 .gitignore，「.env」也會被 git 忽略

  場景: 起手包的 CI 會跑資安檢查，結果一定交給報表
    那麼 「starter/project/.github/workflows/ci.yml」有跑資安檢查，並把結果交給報表

  場景: 起手包的暫時接受清單一開始是空的
    那麼 「starter/project/security-accept.toml」一開始暫時接受 0 個漏洞

  場景: 簡報提到 E2E 有幾個場景時，跟 E2E 規格裡實際的場景數一樣
    當 數出「practice/e2e」裡一共有幾個場景
    那麼 簡報每一處提到 E2E 場景數的地方都跟它一樣

  場景: 網站教學步驟裡的範例報表，結論的寫法跟中文報表實際寫的一樣
    那麼 「site/assets/stepper.js」裡每一句「能不能合併」的結論，都是中文報表實際會寫的結論

  場景: 網站說的合併條件，跟第 4 章教的分支保護設定一樣
    當 讀出第 4 章教的分支保護「Required approvals」要設幾個
    那麼 設的是 0 個時，網站每一頁都沒有說合併前要有人核准
