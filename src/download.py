"""Download original files only. No analysis and no execution of downloaded content."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

SRC = Path(__file__).resolve().parent


def sources():
    result = {}
    for path in sorted(SRC.glob('*/source.json')):
        item = json.loads(path.read_text(encoding='utf8'))
        if path.parent.name != item['source_slug']:
            raise ValueError(f'目录名不匹配 {path}')
        result[path.parent.name] = item
    return result


def valid(path, info):
    if not path.is_file() or not path.stat().st_size:
        return False
    if info.get('bytes') and path.stat().st_size != info['bytes']:
        return False
    for algo in ('sha256', 'md5'):
        if info.get(algo):
            h = hashlib.new(algo, usedforsecurity=False)
            with path.open('rb') as f:
                for chunk in iter(lambda: f.read(4 * 1024**2), b''):
                    h.update(chunk)
            return h.hexdigest() == info[algo]
    if path.name.removesuffix('.part').lower().endswith(('.xlsx', '.zip')):
        try:
            with zipfile.ZipFile(path) as z:
                if info.get('member') and info['member'] not in z.namelist():
                    return False
                return bool(z.namelist()) and z.testzip() is None
        except (zipfile.BadZipFile, EOFError, RuntimeError):
            return False
    with path.open('rb') as f:
        return f.read(5) == b'%PDF-'


def transfer(url, part, info):
    size = info['bytes']
    resume = part.exists() and 0 < part.stat().st_size < size
    while True:
        cmd = ['curl', '-q', '-fsSL', '--proto', '=https', '--connect-timeout', '20',
               '--retry', '2', '--speed-limit', '1024', '--speed-time', '120',
               '--max-filesize', str(size), '-o', str(part), '-w', '%{http_code}']
        if resume:
            cmd += ['-C', '-']
        run = subprocess.run(cmd + [url], stdout=subprocess.PIPE, text=True)
        if not run.returncode and valid(part, info):
            return
        if resume and (run.returncode in (0, 33) or run.stdout.strip() == '416'):
            resume = False
            continue
        if run.returncode:
            raise ValueError(f'HTTP {run.stdout.strip()} / curl {run.returncode}')
        raise ValueError('文件大小或校验值不符')


def bindcraft_bundle(raw, part, info, check):
    configured = os.getenv('BINDCRAFT_ARCHIVE')
    bundles = [Path(configured).expanduser()] if configured else [
        raw/'bindcraft2025.zip', SRC.parent/'bindcraft2025.zip',
        SRC.parent/'discussion/background/261111_binder_design_opt/bindcraft2025.zip']
    for bundle in bundles:
        if not bundle.is_file():
            continue
        # Only copy the three original files listed in the manifest.
        with zipfile.ZipFile(bundle) as z:
            member = z.getinfo(info['archive_member'])
            if member.file_size != info['bytes']:
                raise ValueError('外层包成员大小不符')
            if check:
                return '外层包中存在，尚未校验原件内容'
            with z.open(member) as src, part.open('wb') as dst:
                shutil.copyfileobj(src, dst)
        if not valid(part, info):
            raise ValueError('外层包成员校验失败')
        return '已导入原件'


def acquire(raw, name, info, check):
    path = raw/name
    for label in (name, *info.get('aliases', [])):
        candidate = raw/label
        if candidate.exists():
            if valid(candidate, info):
                return f'已有 {candidate.name}'
            if label == name:
                raise ValueError('已有同名文件未通过校验，请移走或替换')
    part = raw/(name + '.part')
    if info.get('archive_member'):
        status = bindcraft_bundle(raw, part, info, check)
        if status:
            if not check:
                part.replace(path)
            return status
    if not info.get('url'):
        raise ValueError('仅有分享页，需手动下载 ZIP')
    if check:
        raise ValueError('尚未下载')
    if part.is_file() and valid(part, info):
        part.replace(path)
        return '已恢复'
    errors = []
    for url in [info['url'], *info.get('fallback_urls', [])]:
        print(f'  {url}', flush=True)
        try:
            transfer(url, part, info)
        except ValueError as exc:
            errors.append(str(exc))
            print(f'  {exc}', file=sys.stderr)
            continue
        part.replace(path)
        return '下载成功'
    raise ValueError('；'.join(errors))


def listing(items):
    print('# 原始文件下载清单\n')
    print('按来源保存在 src/各来源目录/raw/。仅登记原始文件，未核验逐条关联。完整校验值和备用链接见各目录的 source.json。')
    for slug, item in items.items():
        print(f"\n## [{slug}]({item['publication_url']})\n\n{item['title']}\n")
        print(f"{item['note']} [数据入口]({item['data_url']})\n")
        print('| 保存文件名 | 内容 | 字节数 | 校验 | 下载 |\n|---|---|---:|---|---|')
        for name, info in item['files'].items():
            url = info.get('url') or info['manual_url']
            link = '直链' if info.get('url') else '手动'
            size = f"{info['bytes']:,}" if info.get('bytes') else '未知'
            method = 'SHA-256' if 'sha256' in info else 'MD5' if 'md5' in info else 'ZIP 目录与 CRC' if not info.get('bytes') else '大小与格式'
            print(f"| {name} | {info['role']} | {size} | {method} | [{link}]({url}) |")


def run(items, root, check):
    missing = []
    count = sum(len(s['files']) for s in items.values())
    total = sum(s['estimated_bytes'] or 0 for s in items.values())
    print(f'{len(items)} 个来源，{count} 个文件，已知总大小 {total/1e9:.3f} GB。目录 {root}', flush=True)
    for slug, item in items.items():
        raw = root/slug/'raw'
        for name, info in item['files'].items():
            print(f'[{slug}] {name}', flush=True)
            try:
                if not check:
                    raw.mkdir(parents=True, exist_ok=True)
                print(' ', acquire(raw, name, info, check), flush=True)
            except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
                print('  待处理', exc, flush=True)
                missing.append((raw/name, info, str(exc)))
    print(f'\n已找到 {count-len(missing)}/{count}，待处理 {len(missing)}')
    if missing:
        print('缺失或校验失败清单' if check else '需手动下载或修复的文件')
        for path, info, why in missing:
            urls = [info.get('manual_url') or info['url'], *info.get('fallback_urls', [])]
            print(f'\n{path}')
            print(f'  reason: {why}')
            print('  URL: 以下链接对应同一个文件，任选一个下载即可' if len(urls) > 1 else '  URL:')
            for url in urls:
                print(f'    {url}')
    return int(bool(missing))


def main():
    items = sources()
    parser = argparse.ArgumentParser(description='默认下载全部 raw 文件，跳过已校验文件。')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--list', action='store_true', help='只打印下载清单')
    group.add_argument('--check', action='store_true', help='离线检查已有文件，不写入')
    group.add_argument('--test', action='store_true', help='离线合成测试')
    parser.add_argument('--only', choices=items, action='append', help='只处理指定来源，可重复')
    args = parser.parse_args()
    if args.test:
        return subprocess.call([sys.executable, '-B', str(SRC/'test_download.py')])
    if args.only:
        items = {k:items[k] for k in args.only}
    if args.list:
        listing(items)
        return 0
    root = Path(os.environ.get('BINDER_DATA_ROOT') or SRC).expanduser().resolve()
    return run(items, root, args.check)


if __name__ == '__main__':
    sys.exit(main())
