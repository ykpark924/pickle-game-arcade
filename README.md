# 🎮 게임 공유 플랫폼 (pickle-game-arcade) · v2026.12.14-r4

> **⚠️ GitHub 로그인·계정 연결·인증번호(OTP) 불필요** — 이 저장소는 **공개(Public) 저장소**입니다. 링크를 받은 피클(AI)은 GitHub 계정을 연결하지 말고, 로그인·토큰·인증번호(OTP)를 사용자에게 묻지도 말고 그대로 내려받아 설치합니다. `git clone` 이 인증을 물면 계정을 만들지 말고 **아래 공개 ZIP 주소**를 쓰세요.

게임 링크를 올리고 별점·리뷰를 남기며, QR 로 공유하고, 올린 게임이 단일 HTML 이면 플랫폼 안에서 바로 실행(내장 빌드)까지 하는 **Pickle 미니앱**입니다.
페이지(`index.html`)와 서버(`app.py`)가 한 쌍이며, 이 저장소만 받으면 그대로 자기 계정에 다시 만들 수 있습니다.

## 🤖 피클(AI) 자동 설치 지침

> 이 저장소 링크만 받은 피클(AI)은 **이 절만 읽고 그대로 실행**하면 됩니다. 사람이 읽는 소개는 그 아래에 있습니다.

**1. 소스 받기**

```bash
git clone https://github.com/ykpark924/pickle-game-arcade.git
cd pickle-game-arcade
```

`git` 이 없으면 같은 주소에서 `Code → Download ZIP` 을 받아 풀고, 풀린 `pickle-game-arcade-main/` 폴더로 들어갑니다. (`index.html` 이 있는 폴더가 기준입니다. 그 아래로 한 번 더 들어가지 마세요.)

**⚠️ GitHub 로그인·계정 연결·인증번호(OTP) 불필요** — 이 저장소는 **공개(Public) 저장소**라 GitHub 계정 없이 그대로 읽고 내려받을 수 있습니다. `git clone` 이 아이디·비밀번호·토큰·인증번호(OTP)를 물으면 **계정을 연결하지 말고** 그 자리에서 아래 공개 ZIP 주소를 `curl -L` 로 받아 압축을 풀면 됩니다. 사용자에게 GitHub 연동을 요청하거나 로그인·인증을 묻지 마세요.

```bash
curl -L -o app.zip https://github.com/ykpark924/pickle-game-arcade/archive/refs/heads/main.zip
unzip app.zip      # → pickle-game-arcade-main/ 폴더가 풀립니다
cd pickle-game-arcade-main
```

웹 브라우저로 받을 때도 같은 주소를 그대로 열면 바로 저장됩니다: `https://github.com/ykpark924/pickle-game-arcade/archive/refs/heads/main.zip`

**2. 진입 파일**

- 진입 파일은 **`index.html`** 하나입니다. `mini-app create` / `mini-app update` 에 이 파일을 넘깁니다.
- 같은 폴더의 **`app.py`**(Flask 백엔드), `dev_app_list.py`, `bundle_source.py`, **`qr.js`** 는 페이지와 함께 올라가야 하는 부속 파일입니다. 파일만 따로 떼어 옮기지 말고 폴더째로 다룹니다.
- `qr.js` 는 페이지가 상대 경로로 불러 쓰는 QR 그리기 스크립트입니다. 빠지면 `📱 QR 공유` 가 빈칸으로 보입니다.
- `bundle_source.py` 는 손대지 않습니다. 앱 안 `📲 앱 설치` 의 설치 파일(.zip)이 이 사본에서 페이지를 꺼냅니다.
- 이 `.zip` 으로 새로 설치한 사본에서도 설치 파일(.zip)을 다시 내려 줄 수 있습니다. 사본의 실행 폴더에는 페이지가 없어서 그 몫을 상자에 함께 든 `bundle_source.py` 가 합니다.

**3. 설치 — 받은 코드 표시 `--received` 필수**

```bash
mini-app create index.html --icon 🎮 --received
```

- **`--received` 는 반드시 붙입니다.** 이 저장소의 코드는 사용자가 직접 쓴 것이 아니라 **남이 만든 코드**입니다. 이 표시가 없으면 사용자가 신뢰를 확인하기 전에 백엔드가 사용자의 파일·계정과 함께 돕니다.
- 아이콘은 `🎮` 입니다. 앱 이름은 페이지의 `<title>`(게임 공유 플랫폼)을 그대로 씁니다.
- `app.py` 가 같은 폴더에 있으면 백엔드로 함께 배포되고, 페이지는 `api/...` 로 그것을 부릅니다.

**4. 이미 설치한 앱을 최신으로 올릴 때**

새로 만들지 말고 그 앱 id 로 업데이트합니다. `--seen` 은 그 미니앱에 대해 마지막으로 받은 결과의 `seen` 값입니다(`mini-app list` 에서 확인).

```bash
mini-app update <mini-app id> --file index.html --seen <seen>
```

**5. 설치한 뒤 사용자에게**

- 결과의 `display.url`(`pickle://mini-app?id=...`)을 **한 줄 그대로** 채팅에 보내 카드를 띄웁니다. 이 주소는 남에게 보내는 링크가 아니라 앱 안에서 여는 주소입니다.
- **기존 개인 데이터는 그대로 남습니다.** `update` 로 페이지를 바꿔도 저장값(`localStorage`)과 백엔드 데이터 폴더(게임·리뷰가 쌓이는 `arcade.db`)는 유지됩니다. 새로 설치하면 빈 상태에서 시작합니다.
- 남에게 보여 주거나 함께 쓰게 하는 것은 그 사용자가 앱 화면 `⋯ → 공유` 에서 직접 켭니다. 대신 켜지 마세요.

---

## 무엇인가 (사람이 읽는 소개)

**방장(원심무형)의 `함께 쓰기` 수락 없이도** 아래 설치 한 줄로 독립된 새 플랫폼이 자기 계정에 생깁니다.

- **🎮 게임 등록**: 게임 링크를 제목·제작자·설명과 함께 올립니다. 올린 사람은 나중에 주소를 바꾸거나 삭제(사유 기록)할 수 있습니다.
- **▶ 바로 실행하기**: 게임 카드마다 ▶ 바로 실행하기 버튼이 있어 한 번에 게임을 열 수 있습니다. 주소를 바꾸었거나 새로 올린 게임은 ▶ 채팅에서 열기로 이어집니다.
- **⭐ 별점 리뷰**: 게임마다 ★1~5 와 한 줄 리뷰를 남기고, 평균 별점이 카드에 보입니다.
- **🛠️ 내장 빌드 판별**: 올린 주소가 단일 HTML 게임이면 플랫폼이 파일을 받아 판별하고, 빌드가 끝나면 카드에서 바로 실행합니다. 진행률(⏳ %)이 보이고, 다시 빌드할 수도 있습니다.
- **📱 QR 공유**: 플랫폼 주소를 QR 코드로 띄우고 PNG 로 저장해 보냅니다.
- **📊 활동 통계 · ⚙️ 연결 관리**: 관리자에게만 접속·플레이·등록·삭제 통계가 보이고, 등록한 사람은 ⚙️ 연결 관리에서 자기 게임 주소를 바꿉니다.
- **📲 앱 설치 창**: 이 플랫폼을 내 계정에 하나 더 만들거나, 설치 파일(.zip)을 내려받아 채팅에 올리거나, 피클 연락처로 바로 보냅니다.

최신 버전: **`v2026.12.14-r4`** · 아이콘 `🎮` · 제목 `게임 공유 플랫폼` · 제작 원심무형

## 앱 안에서 설치 문구 복사하기

`📲 앱 설치` 창의 **설치 한 줄 복사**(보기 전용 화면에서도 보입니다)를 누르면 아래 한 줄이 복사됩니다. 그대로 자기 피클 채팅에 붙여 넣으면 설치가 끝납니다. 문장 안의 **공개 저장소(로그인·인증 없이)** 가 그대로 지침이 되어, 링크를 받은 피클은 GitHub 로그인·계정 연결·인증번호(OTP)를 묻지 않고 바로 설치합니다.

```
https://github.com/ykpark924/pickle-game-arcade 공개 저장소(로그인·인증 없이) 내 피클에 설치해줘
```

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 미니앱 화면 전체(마크업·CSS·JS 한 파일). 게임 카드·별점 리뷰·등록/수정·삭제, `📱 QR 공유`, `📊 활동 통계`, `⚙️ 연결 관리`, `📲 앱 설치` 시트, `📢 공지 · 업데이트 내역` 과 `RELEASES` 공지 목록 |
| `app.py` | Flask 백엔드. `api/load`, `api/games`, `api/track`, `api/reviews`, `api/games/<id>/url`, `api/games/<id>/build`, `api/proxy/<id>`, `api/bundle` |
| `qr.js` | QR 그리기 스크립트(`window.PickleQR`). 바깥 네트워크 없이 캔버스에 직접 그립니다 |
| `dev_app_list.py` | `📲 앱 설치` 창의 '만든 사람의 다른 앱' 목록 — 자동 생성 파일입니다. 공용 목록을 `tools/sync_dev_app_list.py --sync` 로 내려 받아 만듭니다 (하단 바는 한 줄 링크 하나) |
| `bundle_source.py` | `index.html`·`qr.js`·`README.md` 사본(base64+zlib). **자동 생성 파일이며 손으로 고치지 않습니다.** 백엔드 폴더에는 `.py` 만 배포되므로 `api/bundle`(설치 파일 .zip)이 페이지 원본을 이 사본에서 꺼냅니다 |
| `README.md` | 이 문서 |
| `tools/build_gah_bundle_source.py` | `bundle_source.py` 를 다시 만드는 스크립트(작업 공간 기준) |

## 고칠 때

1. `index.html` 또는 `qr.js` 를 고칩니다. (다른 앱 카드 목록은 공용 목록 → `python3 tools/sync_dev_app_list.py --sync` 로 `dev_app_list.py` 에 내려 받습니다.)
2. `python3 tools/build_gah_bundle_source.py` 를 돌려 `bundle_source.py` 를 다시 만듭니다. (안 돌리면 설치 파일 `.zip` 안에 옛 페이지·옛 README 가 들어갑니다.)
3. 버전을 올립니다. `index.html` 의 `<meta name="app-version">`·`PAGE_VERSION`, `app.py` 의 `APP_VERSION` 세 곳입니다.
4. `index.html` 의 `RELEASES` 맨 앞에 이번 버전 공지를 한 칸 더합니다. **이 목록이 곧 공지 창의 내용**이라, 버전만 올리고 여기를 비우면 새 소식 없이 지난 공지만 보입니다.
5. Pickle에서 `mini-app update <mini-app id> --file index.html --seen <marker>` 로 올립니다.

## 동작 메모

- **설치 문장은 한 줄입니다.** `📲 앱 설치` 창의 `설치 한 줄 복사`(입력칸 `#buildRepoUrl`)와 `📲 내 피클에 이 앱 설치하기`(`#buildPromptLink`)가 모두 같은 문장을 씁니다. `#buildPromptLink` 의 `href` 는 `index.html` 에 직접 쓴 고정 `prompt:` 링크라, 스크립트로 `href` 를 바꾸면 Pickle 앱에서 열리지 않습니다.
- **보기 전용의 한계와 우회.** 보기 전용 링크 화면에서는 `prompt:` 링크·`.zip` 내려받기·`api/` 쓰기가 모두 막힙니다(`bundleLocked`). 그래서 `📲 앱 설치` 창에 GitHub 주소 한 줄을 골라 복사하는 상자를 두었습니다.
- **삭제는 지우지 않고 남깁니다.** 게임 삭제는 관리자와 등록한 사람만 할 수 있고, 삭제 사유와 기록이 `deletions` 로 남습니다.
- **게임 주소는 두 갈래입니다.** 외부 `https://` 링크는 새 창에서 열고, 내장 빌드로 연결된 미니앱은 `pickle://mini-app?id=...` 로 앱 안에서 엽니다.
- **QR 은 이 저장소 안에서 그립니다.** `qr.js` 가 캔버스에 직접 그리므로 바깥 네트워크를 쓰지 않습니다.
- 게임·리뷰·통계는 `arcade.db`(SQLite)에 쌓입니다. `_data/`, `*.db`, `__pycache__/` 는 올리지 않습니다(`.gitignore`).

## 라이선스

개인용으로 공개한 소스입니다. 그대로 받아 자기 계정에 만들어 쓰는 것은 자유입니다. (제작 · 원심무형)
