# language: zh-TW
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 套用起手包時，檢查需要的程式有沒有裝好
  守門員和自動檢查要靠 uv、git 和專案的 Python 套件才跑得起來。
  缺了什麼要先說清楚，從安全的地方安裝，而且要使用者同意才裝。

  場景: 需要的程式都裝好了
    假設 這台電腦有 uv 和 git
    當 檢查需要的程式
    那麼 檢查通過

  場景大綱: 少了程式時，列出缺什麼、用哪個指令從 winget 安裝
    假設 這台電腦沒有 <程式>
    當 檢查需要的程式
    那麼 檢查沒通過，說明寫「<程式>」
    而且 建議的安裝指令是「<安裝指令>」

    例子:
      | 程式 | 安裝指令                                           |
      | uv   | winget install --id astral-sh.uv -e --source winget |
      | git  | winget install --id Git.Git -e --source winget      |

  場景: 只做檢查時，不會自己安裝任何東西
    假設 這台電腦沒有 uv
    當 檢查需要的程式
    那麼 沒有執行任何安裝

  場景: Python 套件只照 uv.lock 記的指紋安裝
    當 檢查需要的程式
    那麼 安裝 Python 套件的指令是「uv sync --locked」

  場景: 守門員因為沒裝 uv 而擋下時，說明要怎麼安裝
    假設 這台電腦沒有裝 uv
    當 照「.claude/settings.json」的設定，AI 要寫入「app/a.py」
    那麼 動作被擋下
    而且 說明寫「winget install --id astral-sh.uv -e --source winget」
