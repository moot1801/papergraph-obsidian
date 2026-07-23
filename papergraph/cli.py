from __future__ import annotations

import argparse
import sys
from getpass import getpass
from pathlib import Path

from .credentials import (
    CredentialStore,
    PROVIDER_ENV_VARS,
    resolve_api_key_selection,
)
from .graph_config import configure_graph
from .providers import CROSSREF_BASE, OPENALEX_BASE, S2_BASE, ProviderError
from .removal import RemovalPlan
from .workflow import PaperGraph


def confirm_network(yes_network: bool, offline: bool, operation: str) -> None:
    if offline:
        print("오프라인 모드: 공급자 캐시만 사용합니다.")
        return
    print("\n외부 네트워크 요청 승인")
    print(f"- OpenAlex: {OPENALEX_BASE} (primary)")
    print(f"- Semantic Scholar: {S2_BASE} (arXiv/fallback)")
    print(f"- Crossref: {CROSSREF_BASE} (DOI validation)")
    print(f"- 목적: {operation}")
    print("- 영향: 원본 응답을 .papergraph/cache/providers에 저장")
    print("- 예상 요청 수: 루트 1~3회 + reference 수에 따른 batch 요청")
    if yes_network:
        print("- 명령행에서 이번 실행의 네트워크 사용이 승인됨")
        return
    answer = input("위 네트워크 요청을 승인합니까? [y/N]: ").strip().lower()
    if answer not in {"y", "yes", "예", "승인"}:
        raise PermissionError("네트워크 요청이 승인되지 않았습니다.")


def _network_arguments(command: argparse.ArgumentParser) -> None:
    modes = command.add_mutually_exclusive_group()
    modes.add_argument(
        "--yes-network",
        action="store_true",
        help="이번 실행의 학술 API 요청을 명시적으로 승인",
    )
    modes.add_argument(
        "--offline",
        action="store_true",
        help="네트워크 없이 공급자 캐시만 사용",
    )


def _status_argument(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--status",
        choices=("read", "interest"),
        default=None,
        help="루트 논문 상태(신규 기본값: read, 기존 루트: 현재 상태 유지)",
    )


def confirm_paper(document: dict, yes_paper: bool = False) -> bool:
    authors = document.get("authors") or []
    shown_authors = ", ".join(authors[:5]) if authors else "Unknown"
    if len(authors) > 5:
        shown_authors += f" 외 {len(authors) - 5}명"

    print("\n조회된 논문")
    print(f"- 제목: {document.get('title') or 'Unknown'}")
    print(f"- ID: {document['id']}")
    print(f"- 연도: {document.get('year') or 'Unknown'}")
    print(f"- 저자: {shown_authors}")
    print(f"- 상태: {document.get('status') or 'Unknown'}")
    print(f"- 출처: {', '.join(document.get('sources') or []) or 'Unknown'}")
    if document.get("name"):
        print(f"- 별칭: {document['name']}")

    if yes_paper:
        print("- 명령행에서 이 논문이 맞는 것으로 확인됨")
        return True
    answer = input("이 논문이 맞습니까? [y/N]: ").strip().lower()
    return answer in {"y", "yes", "예", "승인"}


def confirm_removal(yes: bool = False) -> bool:
    if yes:
        return True
    answer = input("위 제거 계획대로 진행합니까? [y/N]: ").strip().lower()
    return answer in {"y", "yes", "예", "승인"}


def print_removal_plan(plan: RemovalPlan) -> None:
    print("\n논문 제거 계획")
    print(f"- 제목: {plan.target_title}")
    print(f"- ID: {plan.target_id}")
    if plan.target_name:
        print(f"- 별칭: {plan.target_name}")
    action = "reference로 강등" if plan.target_is_demoted else "완전 제거"
    print(f"- 대상 처리: {action}")
    print(
        "- 이 논문을 인용하는 남은 루트: "
        + (", ".join(plan.incoming_roots) if plan.incoming_roots else "없음")
    )
    print(f"- 삭제되는 노드: {len(plan.removed_ids)}개")
    print(f"- 함께 삭제되는 고아 reference: {len(plan.orphan_ids)}개")
    print(f"- 제거되는 edge: {plan.removed_edge_count}개")
    print("- 외부 API 호출: 없음")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m papergraph",
        description="JSON + Jinja2 기반 Obsidian 논문 인용 그래프 생성기",
    )
    parser.add_argument(
        "--vault",
        type=Path,
        default=Path.cwd(),
        help="Obsidian Vault 경로(기본값: 현재 디렉터리)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="논문과 1단계 references JSON 수집")
    fetch.add_argument("identifier", help="DOI 또는 arXiv ID")
    fetch.add_argument("--name", help="사용자 별칭")
    fetch.add_argument("--refresh", action="store_true", help="호환용 옵션")
    _status_argument(fetch)
    _network_arguments(fetch)

    add = commands.add_parser("add", help="JSON 수집 후 Markdown 전체 렌더링")
    add.add_argument("identifier", help="DOI 또는 arXiv ID")
    add.add_argument("--name", help="사용자 별칭")
    add.add_argument("--refresh", action="store_true", help="호환용 옵션")
    _status_argument(add)
    add.add_argument(
        "--yes-paper",
        action="store_true",
        help="조회된 논문이 맞는지 묻지 않고 추가",
    )
    _network_arguments(add)

    render = commands.add_parser("render", help="저장된 JSON으로 Markdown 생성")
    target = render.add_mutually_exclusive_group(required=True)
    target.add_argument("identifier", nargs="?", help="호환용 ID; 영향 노드를 재렌더링")
    target.add_argument("--all", action="store_true", help="모든 JSON 렌더링")

    migrate = commands.add_parser(
        "migrate", help="Papers.md를 기준으로 전체 환경 재구축"
    )
    migrate.add_argument("--all", action="store_true", required=True)
    migrate.add_argument("--source", type=Path, default=Path("Papers.md"))
    _network_arguments(migrate)

    remove = commands.add_parser("remove", help="루트 논문을 로컬 그래프에서 제거")
    remove.add_argument("identifier", help="DOI 또는 arXiv ID")
    remove.add_argument(
        "--dry-run", action="store_true", help="변경 없이 제거 계획만 출력"
    )
    remove.add_argument("--yes", action="store_true", help="제거 확인 생략")

    sync = commands.add_parser(
        "sync", help="deprecated: add --refresh와 동일하게 동작"
    )
    sync.add_argument("identifier")
    sync.add_argument("--name")
    _status_argument(sync)
    _network_arguments(sync)

    keys = commands.add_parser("keys", help="Conda 환경의 API 키 프로필 관리")
    key_commands = keys.add_subparsers(dest="keys_command", required=True)
    key_add = key_commands.add_parser("add", help="API 키 프로필 등록")
    key_add.add_argument("provider", choices=PROVIDER_ENV_VARS)
    key_add.add_argument("profile")
    key_add.add_argument("--force", action="store_true", help="기존 프로필 교체")
    key_list = key_commands.add_parser("list", help="등록된 프로필 목록")
    key_list.add_argument("provider", nargs="?", choices=PROVIDER_ENV_VARS)
    key_use = key_commands.add_parser("use", help="활성 프로필 전환")
    key_use.add_argument("provider", choices=PROVIDER_ENV_VARS)
    key_use.add_argument("profile")
    key_current = key_commands.add_parser("current", help="활성 프로필 확인")
    key_current.add_argument("provider", choices=PROVIDER_ENV_VARS)
    key_show = key_commands.add_parser("show", help="API 키 일부를 마스킹하여 확인")
    key_show.add_argument("provider", choices=PROVIDER_ENV_VARS)
    key_show.add_argument("profile", nargs="?", help="기본값: 활성 프로필")
    key_remove = key_commands.add_parser("remove", help="API 키 프로필 삭제")
    key_remove.add_argument("provider", choices=PROVIDER_ENV_VARS)
    key_remove.add_argument("profile")
    key_remove.add_argument("--yes", action="store_true", help="삭제 확인 생략")

    commands.add_parser("validate", help="JSON·Markdown·reference 무결성 검사")
    commands.add_parser("configure-graph", help="Obsidian Graph View 설정 적용")
    return parser


def run_keys(args: argparse.Namespace) -> int:
    store = CredentialStore.for_active_conda()
    if args.keys_command == "add":
        secret = getpass("API 키: ")
        confirmation = getpass("API 키 확인: ")
        if secret != confirmation:
            raise ValueError("입력한 API 키가 서로 다릅니다.")
        store.add(args.provider, args.profile, secret, force=args.force)
        active = store.active_profile(args.provider)
        suffix = " (활성)" if active == args.profile else ""
        print(f"API 키 프로필 등록 완료: {args.provider}/{args.profile}{suffix}")
        return 0

    if args.keys_command == "list":
        providers = [args.provider] if args.provider else list(PROVIDER_ENV_VARS)
        for provider in providers:
            active = store.active_profile(provider)
            print(f"{provider} API 키 프로필")
            profiles = store.profiles(provider)
            if not profiles:
                print("  등록된 프로필 없음")
            for profile in profiles:
                marker = "*" if profile == active else " "
                print(f"{marker} {profile}")
        return 0

    if args.keys_command == "use":
        store.use(args.provider, args.profile)
        print(f"활성 API 키 전환 완료: {args.provider}/{args.profile}")
        return 0

    if args.keys_command == "current":
        active = store.active_profile(args.provider)
        if active:
            print(f"{args.provider}/{active}")
        else:
            print(f"{args.provider}: 활성 프로필 없음")
        return 0

    if args.keys_command == "show":
        profile, masked = store.masked_key(args.provider, args.profile)
        print(f"{args.provider}/{profile}: {masked}")
        return 0

    if args.keys_command == "remove":
        if not args.yes:
            answer = input(
                f"{args.provider}/{args.profile} 프로필을 삭제합니까? [y/N]: "
            ).strip().lower()
            if answer not in {"y", "yes", "예", "승인"}:
                print("API 키 프로필 삭제를 취소했습니다.")
                return 0
        store.remove(args.provider, args.profile)
        print(f"API 키 프로필 삭제 완료: {args.provider}/{args.profile}")
        return 0
    return 2


def print_api_key_selections() -> None:
    print("\nAPI 키 선택")
    for provider, label in (
        ("openalex", "OpenAlex"),
        ("semantic-scholar", "Semantic Scholar"),
    ):
        selection = resolve_api_key_selection(provider)
        print(f"- {label}: {selection.description}")


def run(args: argparse.Namespace) -> int:
    if args.command == "keys":
        return run_keys(args)

    if args.command == "configure-graph":
        configure_graph(args.vault.resolve())
        print("Obsidian Graph View 설정 완료")
        return 0

    if args.command == "validate":
        graph = PaperGraph(args.vault, with_providers=False)
        errors = graph.validate(require_notes=True)
        if errors:
            print("\n".join(f"- {error}" for error in errors))
            return 1
        documents = graph.repository.documents()
        edges = sum(len(value["references"]) for value in documents)
        print(f"검증 완료: JSON/노드 {len(documents)}개, edge {edges}개")
        return 0

    if args.command == "remove":
        graph = PaperGraph(args.vault, with_providers=False)
        plan = graph.plan_remove(args.identifier)
        print_removal_plan(plan)
        if args.dry_run:
            print("Dry run 완료: 변경된 파일이 없습니다.")
            return 0
        if not confirm_removal(args.yes):
            print("논문 제거를 취소했습니다. 변경된 파일이 없습니다.")
            return 0
        backup = graph.apply_removal(plan)
        print(f"논문 제거 완료: {plan.target_id}")
        print(f"백업: {backup}")
        return 0

    if args.command == "render":
        graph = PaperGraph(args.vault, with_providers=False)
        if args.identifier and not graph.repository.get(args.identifier):
            raise ValueError(f"저장된 JSON을 찾을 수 없습니다: {args.identifier}")
        paths = graph.render_all()
        print(f"렌더링 완료: {len(paths)}개")
        return 0

    operation = {
        "fetch": "정규화 JSON 및 모든 1단계 reference 수집",
        "add": "JSON 수집과 Obsidian Markdown 생성",
        "sync": "기존 논문의 reference 새로 수집",
        "migrate": "기존 전체 논문의 metadata/reference 재수집",
    }[args.command]
    confirm_network(args.yes_network, args.offline, operation)
    if not args.offline:
        print_api_key_selections()
    graph = PaperGraph(args.vault, offline=args.offline, with_providers=True)

    if args.command == "fetch":
        root, references = graph.fetch(
            args.identifier,
            name=args.name,
            status=args.status,
        )
        print(
            f"JSON 저장 완료: {root['display_name']}, "
            f"references {len(references)}개 "
            f"({root['reference_collection']['status']})"
        )
        return 0

    if args.command == "add":
        result = graph.add(
            args.identifier,
            name=args.name,
            status=args.status,
            confirm=lambda root: confirm_paper(root, args.yes_paper),
        )
        if result is None:
            print("논문 추가를 취소했습니다. 생성된 파일은 없습니다.")
            return 0
        root, references, _ = result
        print(
            f"생성 완료: {root['display_name']}, "
            f"references {len(references)}개 "
            f"({root['reference_collection']['status']})"
        )
        print("Papers.md 기준 목록 반영 완료")
        return 0

    if args.command == "sync":
        print("경고: sync는 deprecated입니다. add --refresh를 사용하세요.")
        root, references, _ = graph.add(
            args.identifier,
            name=args.name,
            status=args.status,
        )
        print(
            f"생성 완료: {root['display_name']}, "
            f"references {len(references)}개 "
            f"({root['reference_collection']['status']})"
        )
        return 0

    if args.command == "migrate":
        source = args.source
        if not source.is_absolute():
            source = args.vault / source
        backup, roots, references = graph.migrate_all(source)
        print(
            f"마이그레이션 완료: 루트 {roots}개, reference {references}개, "
            f"백업 {backup}"
        )
        return 0
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\n사용자가 작업을 취소했습니다.", file=sys.stderr)
        return 130
    except (
        OSError,
        ValueError,
        RuntimeError,
        ProviderError,
        PermissionError,
    ) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
