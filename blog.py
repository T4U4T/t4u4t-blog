#!/usr/bin/env python3
"""CLI unificada para gerenciar o blog T4U4T (posts, build e deploy)."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BLOG_DIR = ROOT_DIR / "blog"
CONTENT_DIR = BLOG_DIR / "content"
CATEGORIES = ("tutoriais", "opinioes", "hipoteses", "recomendacoes")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tiff", ".tif", ".avif", ".heic"}


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    ans = input(f"{prompt} {suffix}: ").strip().lower()
    if not ans:
        return default
    return ans not in {"n", "no", "nao", "não"}


def run_cmd(cmd: list[str], cwd: Path = ROOT_DIR, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, check=check)


def choose_category(cat_arg: str | None) -> str:
    if cat_arg:
        if cat_arg not in CATEGORIES:
            sys.exit(f"Categoria inválida: {cat_arg}. Use: {', '.join(CATEGORIES)}")
        return cat_arg

    print("Escolha a categoria:")
    for idx, cat in enumerate(CATEGORIES, start=1):
        print(f"  {idx}) {cat}")
    raw = input("Opção [1-4]: ").strip()
    if raw in {"1", "2", "3", "4"}:
        return CATEGORIES[int(raw) - 1]
    if raw in CATEGORIES:
        return raw
    sys.exit("Opção inválida.")


def create_post(cat_arg: str | None = None, title_arg: str | None = None, edit: bool = True) -> tuple[Path, str]:
    cat = choose_category(cat_arg)
    title = title_arg if title_arg is not None else input("Título do post: ").strip()
    if not title.strip():
        sys.exit("O título não pode ficar vazio.")

    slug = slugify(title)
    if not slug:
        sys.exit("Não foi possível gerar um slug válido a partir do título.")

    rel_path = Path(cat) / f"{slug}.md"
    full_path = CONTENT_DIR / rel_path
    if full_path.exists():
        sys.exit(f"Arquivo já existe: {full_path}")

    run_cmd(["hugo", "new", "content", str(rel_path)], cwd=BLOG_DIR)

    # Garante o título exato digitado no frontmatter
    content = full_path.read_text(encoding="utf-8")
    escaped_title = title.replace('"', '\\"')
    content = re.sub(r"^title: .*$", f'title: "{escaped_title}"', content, count=1, flags=re.MULTILINE)
    full_path.write_text(content, encoding="utf-8")
    print(f"Post criado em: {full_path}")

    if edit and ask_yes_no(f"Abrir no editor ({os.environ.get('EDITOR', 'nano')}) agora?", default=True):
        editor = os.environ.get("EDITOR", "nano")
        run_cmd([editor, str(full_path)], cwd=ROOT_DIR)

    return full_path, title


def strip_image_metadata() -> None:
    images: list[Path] = []
    public_dir = BLOG_DIR / "public"
    for path in BLOG_DIR.rglob("*"):
        if public_dir in path.parents:
            continue
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS:
            images.append(path)

    if not images:
        print("Nenhuma imagem encontrada em blog/.")
        return

    str_paths = [str(p) for p in images]
    if shutil.which("exiftool"):
        run_cmd(["exiftool", "-all=", "-overwrite_original", *str_paths])
        print(f"Metadados removidos com exiftool ({len(images)} arquivo(s)).")
    elif shutil.which("mogrify"):
        run_cmd(["mogrify", "-strip", *str_paths])
        print(f"Metadados removidos com ImageMagick ({len(images)} arquivo(s)).")
    else:
        print("Aviso: instale 'exiftool' ou 'imagemagick' para remover metadados de imagens.", file=sys.stderr)


def validate_build() -> None:
    print("Validando build com Hugo (hugo --gc --minify)...")
    run_cmd(["hugo", "--gc", "--minify"], cwd=BLOG_DIR)


def git_status_lines() -> list[str]:
    res = subprocess.run(["git", "status", "-s"], cwd=ROOT_DIR, text=True, capture_output=True, check=True)
    return [line for line in res.stdout.splitlines() if line.strip()]


def list_drafts() -> list[Path]:
    drafts: list[Path] = []
    if not CONTENT_DIR.exists():
        return drafts
    for md in sorted(CONTENT_DIR.rglob("*.md")):
        if md.name == "_index.md":
            continue
        text = md.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"^draft:\s*true\s*$", text, re.MULTILINE):
            drafts.append(md)
    return drafts


def show_status() -> None:
    lines = git_status_lines()
    print("=== Status do repositório ===")
    if lines:
        for line in lines:
            print(f"  {line}")
    else:
        print("  Árvore limpa (nenhuma alteração pendente).")

    drafts = list_drafts()
    print("\n=== Rascunhos (draft: true) ===")
    if drafts:
        for d in drafts:
            print(f"  - {d.relative_to(ROOT_DIR)}")
    else:
        print("  Nenhum rascunho encontrado.")


def publish_draft(file_arg: str) -> Path:
    target = Path(file_arg)
    if not target.is_absolute():
        target = (ROOT_DIR / file_arg).resolve()
    if not target.exists():
        sys.exit(f"Arquivo não encontrado: {target}")

    text = target.read_text(encoding="utf-8")
    new_text, count = re.subn(r"^draft:\s*true\s*$", "draft: false", text, count=1, flags=re.MULTILINE)
    if count == 0:
        print(f"Aviso: 'draft: true' não encontrado em {target} (talvez já esteja publicado).")
    else:
        target.write_text(new_text, encoding="utf-8")
        print(f"Publicado (draft: false): {target.relative_to(ROOT_DIR)}")
    return target


def apply_changes(
    message: str | None = None,
    do_build: bool = True,
    do_strip: bool = True,
    do_push: bool = True,
    interactive: bool = True,
    default_msg: str | None = None,
) -> None:
    if do_strip and (not interactive or ask_yes_no("Remover metadados das imagens em blog/ antes do commit?", default=True)):
        strip_image_metadata()

    if do_build:
        validate_build()

    lines = git_status_lines()
    if not lines:
        print("Nenhuma alteração pendente para commitar.")
        return

    print("\nAlterações detectadas:")
    for line in lines:
        print(f"  {line}")

    if interactive and not ask_yes_no("\nFazer git add, commit e push agora?", default=True):
        print("Sem commit. Alterações mantidas localmente.")
        return

    commit_msg = message
    if not commit_msg:
        fallback = default_msg or "chore: atualizar sistema do blog"
        if interactive:
            entered = input(f"Mensagem do commit [{fallback}]: ").strip()
            commit_msg = entered or fallback
        else:
            commit_msg = fallback

    run_cmd(["git", "add", "-A"], cwd=ROOT_DIR)
    run_cmd(["git", "commit", "-m", commit_msg], cwd=ROOT_DIR)
    if do_push:
        run_cmd(["git", "push"], cwd=ROOT_DIR)
        print("Publicado! O Cloudflare Pages fará o deploy em segundos.")
    else:
        print("Commit criado localmente (--no-push ativo).")


def interactive_menu() -> None:
    print("=== T4U4T Blog CLI ===")
    print("  1) Novo post")
    print("  2) Aplicar modificações do sistema (build + commit + push)")
    print("  3) Ambos (novo post + aplicar modificações)")
    print("  4) Ver status e rascunhos")
    choice = input("Escolha [1-4]: ").strip()

    if choice == "1":
        _, title = create_post()
        if ask_yes_no("Deseja publicar/aplicar agora?", default=False):
            apply_changes(default_msg=f"post: {title}", interactive=True)
    elif choice == "2":
        apply_changes(interactive=True)
    elif choice == "3":
        _, title = create_post()
        apply_changes(default_msg=f"post: {title}", interactive=True)
    elif choice == "4":
        show_status()
    else:
        sys.exit("Opção inválida.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blog.py",
        description="CLI unificada do blog T4U4T: crie posts, aplique modificações do sistema ou faça ambos.",
    )
    sub = parser.add_subparsers(dest="command")

    p_post = sub.add_parser("post", help="Criar apenas um novo post")
    p_post.add_argument("--cat", choices=CATEGORIES, help="Categoria do post")
    p_post.add_argument("--title", help="Título do post")
    p_post.add_argument("--no-edit", action="store_true", help="Não abrir o editor após criar")
    p_post.add_argument("--publish", action="store_true", help="Validar build, commitar e enviar após criar")
    p_post.add_argument("-m", "--message", help="Mensagem de commit (usada com --publish)")

    p_apply = sub.add_parser("apply", help="Aplicar modificações do sistema (strip, build, commit e push)")
    p_apply.add_argument("-m", "--message", help="Mensagem de commit")
    p_apply.add_argument("--no-build", action="store_true", help="Pular validação com hugo --gc --minify")
    p_apply.add_argument("--no-strip", action="store_true", help="Pular remoção de metadados de imagens")
    p_apply.add_argument("--no-push", action="store_true", help="Fazer apenas commit local, sem git push")
    p_apply.add_argument("-y", "--yes", action="store_true", help="Executar sem confirmações interativas")

    p_all = sub.add_parser("all", help="Criar novo post E aplicar todas as modificações pendentes em uma única execução")
    p_all.add_argument("--cat", choices=CATEGORIES, help="Categoria do post")
    p_all.add_argument("--title", help="Título do post")
    p_all.add_argument("-m", "--message", help="Mensagem de commit")
    p_all.add_argument("--no-edit", action="store_true", help="Não abrir o editor após criar")
    p_all.add_argument("--no-build", action="store_true", help="Pular validação com hugo --gc --minify")
    p_all.add_argument("--no-strip", action="store_true", help="Pular remoção de metadados de imagens")
    p_all.add_argument("--no-push", action="store_true", help="Fazer apenas commit local, sem git push")
    p_all.add_argument("-y", "--yes", action="store_true", help="Executar sem confirmações interativas")

    p_pub = sub.add_parser("publish", help="Mudar draft: true para draft: false em um rascunho")
    p_pub.add_argument("file", help="Caminho do arquivo .md")
    p_pub.add_argument("--apply", action="store_true", help="Já rodar build, commit e push após publicar")
    p_pub.add_argument("-m", "--message", help="Mensagem de commit (usada com --apply)")

    p_prev = sub.add_parser("preview", help="Gerar PDF editorial dos rascunhos com marca d'água")
    p_prev.add_argument("files", nargs="+", help="Arquivos .md a incluir no PDF")
    p_prev.add_argument("-o", "--output", help="Caminho do PDF de saída")

    sub.add_parser("status", help="Mostrar git status e rascunhos pendentes")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        interactive_menu()
        return

    if args.command == "status":
        show_status()
    elif args.command == "post":
        _, title = create_post(args.cat, args.title, edit=not args.no_edit)
        if args.publish:
            apply_changes(message=args.message, default_msg=f"post: {title}", interactive=False)
    elif args.command == "apply":
        apply_changes(
            message=args.message,
            do_build=not args.no_build,
            do_strip=not args.no_strip,
            do_push=not args.no_push,
            interactive=not args.yes,
        )
    elif args.command == "all":
        _, title = create_post(args.cat, args.title, edit=not args.no_edit)
        apply_changes(
            message=args.message,
            do_build=not args.no_build,
            do_strip=not args.no_strip,
            do_push=not args.no_push,
            interactive=not args.yes,
            default_msg=f"post: {title}",
        )
    elif args.command == "publish":
        target = publish_draft(args.file)
        if args.apply:
            apply_changes(
                message=args.message,
                default_msg=f"post: {target.stem}",
                interactive=False,
            )
    elif args.command == "preview":
        cmd = [sys.executable, str(ROOT_DIR / "render_pdf.py"), *args.files]
        if args.output:
            cmd.extend(["-o", args.output])
        run_cmd(cmd, cwd=ROOT_DIR)


if __name__ == "__main__":
    main()
