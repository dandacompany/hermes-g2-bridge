# Even G2에서 내 Hermes 봇과 대화하기

Windows PC 또는 Mac에서 G2 Bridge를 켜고 iPhone의 Even 앱에 봇을 등록합니다. Even Hub 개발자 계정이나 별도 안경 플러그인은 필요 없습니다. 먼저 봇 하나로 연결한 뒤 원하는 봇을 더 등록하세요.

## 1. 컴퓨터에서 준비하기

- Hermes Desktop의 로컬 기본 프로필 소유자로 진행합니다. Bot Mode에서 연결할 봇의 **Bot Chat**을 열고 답이 오는지 확인하세요. 봇마다 게이트웨이가 실행 중이어야 합니다.
- 컴퓨터와 iPhone에서 Tailscale을 같은 사설망에 연결합니다. iPhone의 VPN을 켜 두고, 이 폰만 브리지에 접근하도록 Tailscale 정책을 설정하세요.
- 이 플러그인은 같은 Wi-Fi에 있어도 일반 공유기 주소를 받지 않습니다. `127.0.0.1`은 컴퓨터 자체 테스트용입니다.

**Windows**: Hermes가 설치된 Windows에서 PowerShell을 엽니다. WSL 안의 Hermes와 Windows용 Desktop을 섞지 마세요. `tailscale ip -4` 또는 Tailscale 앱에서 **PC의 IPv4 주소**를 확인합니다. 방화벽에 막힐 때만 Windows Defender 방화벽 고급 설정에서 인바운드 TCP 규칙의 로컬 주소를 PC의 Tailscale IP, 포트를 아래에서 선택한 실제 포트, 원격 주소를 iPhone의 Tailscale IP로 한정하세요. 전체 네트워크 허용이나 공유기 포트 개방은 필요 없습니다.

**macOS**: 터미널을 열고 Tailscale 메뉴 또는 `tailscale ip -4`에서 **Mac의 IPv4 주소**를 확인합니다. iPhone의 IP를 넣지 마세요.

두 운영체제에서 설치 명령은 같습니다. 카탈로그 등재 전에는 아래 저장소로 설치하세요. 특정 버전을 설치하려면 명령 끝에 `--ref`와 릴리스의 전체 커밋 SHA를 추가하세요.

```text
hermes -p default plugins install https://github.com/dandacompany/hermes-g2-bridge --enable
```

기본 프로필의 [Hermes Secrets](https://hermes-agent.nousresearch.com/docs/user-guide/secrets)에 `G2_BRIDGE_TOKEN`을 등록합니다. 비밀번호 관리자로 무작위 영문 대소문자와 숫자 64자를 만들어 쓰세요. 이 토큰 하나로 선택한 **모든 봇의 메인 대화와 도구**에 접근할 수 있습니다. 다른 서비스의 API 키나 게이트웨이 토큰을 재사용하지 마세요. 채팅으로 보내지 말고 비밀번호 관리자를 통해 폰에서도 같은 값을 사용하세요.

## 2. G2 Bridge 켜기

![예시 프로필 두 개로 구성한 G2 Bridge 화면](desktop.png)

위 사진은 테스트용입니다. iPhone에서 쓸 때는 사진 속 루프백 주소 대신 컴퓨터의 Tailscale 주소를 넣으세요.

1. Hermes Desktop의 **Capabilities → Plugins**에서 기본 프로필의 **G2 Bridge**를 활성화하고 사이드바에서 엽니다. 플러그인 활성화와 서버 시작은 별개입니다.
2. `G2_BRIDGE_TOKEN ready`가 보여야 합니다. `missing`이면 기본 프로필의 키 이름과 값을 확인하고 백엔드가 새 키를 읽은 뒤 **Refresh**를 누르세요.
3. **Bind Host**에 컴퓨터의 Tailscale IPv4, **Port**에 사용하지 않는 포트를 넣습니다. 기본값은 `18790`입니다. `0`을 쓰면 시작할 때 실제 포트가 정해집니다.
4. **Profiles & Route Aliases**에서 연결할 봇을 체크합니다. 별칭은 `work`, `study`처럼 서로 다르게 정합니다. 영문 소문자나 숫자로 시작하며 `-`와 `_`도 사용할 수 있습니다.
5. **Turn ON**을 누릅니다. 상단에 `ON`과 주소가 표시되면 원하는 봇 옆 **Copy**로 URL 전체를 복사합니다. iPhone에는 아래 예시 대신 복사한 주소를 넣으세요.

```text
http://<컴퓨터의 Tailscale IPv4>:18790/work/v1/chat/completions
```

## 3. iPhone의 Even 앱에서 등록하기

1. Even 앱 홈에서 **Even AI** 카드를 누릅니다. **EvenHub** 탭이 아닙니다.
2. 대화창 오른쪽 위에서 가로 슬라이더 두 줄 모양의 **설정**을 누릅니다.
3. **Even AI 설정** 화면 아래쪽에서 **에이전트 설정**을 엽니다.
4. 저장된 봇이 많으면 목록 끝까지 내려 **사용자 지정 에이전트** 오른쪽의 **＋**를 누릅니다. 기존 봇을 누르면 사용 중인 봇이 바뀔 수 있습니다.
5. 새 화면에서 아래 세 칸을 채우고 **저장**을 누릅니다.

| 입력란 | 넣을 값 |
| --- | --- |
| 에이전트 이름 | 안경에서 구분할 이름. 예: 업무 봇 |
| URL | **Copy**로 복사한 전체 주소. 봇 별칭과 `/v1/chat/completions`까지 포함합니다. |
| Token | `G2_BRIDGE_TOKEN`의 실제 값만 입력합니다. `Bearer`나 따옴표를 붙이지 않습니다. |

6. 목록에서 저장한 봇을 선택하고 **사용 중** 표시를 확인하세요. 다른 봇은 이름과 URL만 바꿔서 별도로 등록합니다. 같은 브리지의 토큰은 그대로 씁니다.

## 4. 안경으로 확인하기

G2에서 Even AI를 열고 “테스트입니다. 연결됐다고 한 문장으로 답해 줘”라고 물어보세요. **선택한 봇의 Desktop 대화창에 질문이 보이고 안경에서 답을 읽을 수 있어야** 연결된 것입니다. 저장 성공은 연결 주소와 인증만 확인합니다. 같은 Bot Chat을 이어 쓰지만 Desktop의 이전 대화가 Even 앱에 자동으로 복사되지는 않습니다.

| 증상 | 먼저 확인할 것 |
| --- | --- |
| 저장 실패 | 양쪽 Tailscale 연결, PC 절전 여부, `ON`에 표시된 포트, 별칭과 토큰이 맞는지 확인합니다. |
| 저장은 되지만 답이 없음 | 해당 봇의 게이트웨이, Bot Chat 진행 중인 작업과 승인 요청을 확인합니다. 이미 접수됐을 수 있으므로 재전송 전에 Desktop을 확인하세요. |
| 봇 또는 주소 변경 | **Turn OFF** 후 설정을 바꾸고 다시 켭니다. 변경된 URL은 Even 앱에서도 수정합니다. 토큰 교체 시 모든 등록 항목을 갱신하세요. |
| 재시작 후 꺼져 있음 | Tailscale과 기본 프로필 키가 준비되고 포트가 비어 있는지 확인한 뒤 켜세요. ON 상태는 백엔드 시작 시 복원하며 OFF 상태는 유지합니다. 컴퓨터가 꺼지거나 백엔드가 종료되면 연결할 수 없습니다. |

[Even 공식 Custom Agent 설명](https://support.evenrealities.com/hc/en-us/articles/18505639031055-Custom-Agent-Setup-Guide) · [플러그인 권한과 제약](../README.md#security-behavior-and-compatibility)
