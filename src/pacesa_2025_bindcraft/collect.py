"""Retrospective import of the Nature supplement and Zenodo v3."""
import argparse, csv, hashlib, json, math, os, re, shutil, subprocess, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path

S = json.loads(Path(__file__).with_name('source.json').read_text())
AA = dict(zip("ALA ARG ASN ASP CYS GLN GLU GLY HIS ILE LEU LYS MET PHE PRO SER THR TRP TYR VAL".split(), "ARNDCQEGHILKMFPSTWYV"))
KEY = [S['source_slug'], S['release_id']]
PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = PROJECT / 'data'


def norm(s):
    return re.sub('[^a-z0-9]', '', s.lower())


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


def staged_archive():
    configured = os.environ.get('BINDCRAFT_ARCHIVE')
    if configured:
        return Path(configured).expanduser().resolve(strict=True)
    for path in (PROJECT/'bindcraft2025.zip',
                 PROJECT/'discussion/background/261111_binder_design_opt/bindcraft2025.zip'):
        if path.is_file():
            return path
    return None


def fetch(path, meta):
    def valid(f):
        return f.stat().st_size == meta['bytes'] and hashlib.sha256(f.read_bytes()).hexdigest() == meta['sha256']
    if path.exists():
        if not valid(path):
            raise ValueError(f'Invalid existing file {path}')
        return
    part = path.with_suffix('.part')
    staged = staged_archive()
    if staged:
        print(f'Importing {path.name} from {staged}', flush=True)
        folder = 'archives' if path.suffix=='.zip' else 'supplementary'
        with zipfile.ZipFile(staged) as z:
            member = z.getinfo(f'bindcraft2025/{folder}/{path.name}')
            if member.file_size != meta['bytes']:
                raise ValueError(member.filename)
            part.write_bytes(z.read(member))
        if not valid(part):
            raise ValueError(f'Checksum failed: {path.name}')
        part.replace(path)
        return
    if not shutil.which('curl'):
        raise OSError('Missing curl. Install curl or set BINDCRAFT_ARCHIVE.')
    if part.is_file() and valid(part):
        part.replace(path)
        return
    resume = part.is_file() and 0 < part.stat().st_size < meta['bytes']
    for url in [meta['url'], *meta.get('fallback_urls', [])]:
        print(f'Downloading {path.name} from {url}', flush=True)
        while True:
            args = ['curl','-q','-fLsS','--proto','=https','--retry','2','--limit-rate','3M',
                    '--connect-timeout','15','--max-time','180','--write-out','%{http_code}',
                    '--max-filesize',str(meta['bytes']),'-o',str(part)]
            if resume:
                args += ['-C','-']
            result = subprocess.run(args+[url], stdout=subprocess.PIPE, text=True)
            if not result.returncode and part.is_file() and valid(part):
                part.replace(path)
                return
            reason = f'curl {result.returncode}' if result.returncode else 'size or SHA-256 mismatch'
            print(f'{path.name}: HTTP {result.stdout.strip()} ({reason}) at {url}', file=sys.stderr)
            # Retry the same endpoint only when the partial copy or a range request failed.
            if resume and (result.returncode in (0, 33) or result.stdout.strip() == '416'):
                resume = False
                continue
            resume = False
            break
    raise ValueError(f'No verified download for {path.name}')


def chains(data):
    residues = defaultdict(dict)
    for line in data.decode('ascii', errors='replace').splitlines():
        if line.startswith('ATOM  ') and line[12:16].strip() == 'CA' and line[16] in ' A':
            residues[line[21]].setdefault(line[22:27], AA.get(line[17:20], 'X'))
    return {k: ''.join(v.values()) for k,v in residues.items()}


def evidence(pdftext, target):
    # Keep page context because a PDF row may span lines or use merged cells.
    result = []
    for i,page in enumerate(pdftext.split('\f'),1):
        if 'hotspot' not in norm(page) and 'supplementarytable1' not in norm(page):
            continue
        lines = page.splitlines()
        for j,line in enumerate(lines):
            if norm(target) and norm(target) in norm(line):
                result.append(dict(page=i, context=lines[max(0,j-1):j+2]))
    return result


def process(rows, archive, pdftext, dest):
    out = dest/'outputs'
    inp = dest/'input'
    for folder in [inp,out/'models']:
        folder.mkdir(parents=True, exist_ok=True)
    targets = sorted({r['Target'] for r in rows})
    refs = {norm(k):v for k,v in S['reference_pdb'].items()}
    settings = [dict(input_id=t, reference_pdb=refs.get(norm(t)), actual_input_file=None,
                     hotspot_residues=None, hotspot_status='unverified', length_range=None,
                     table_1_candidates=evidence(pdftext,t)) for t in targets]
    save(inp/'input.json',settings)
    if pdftext:
        (inp/'supplement.txt').write_text(pdftext,encoding='utf8')
    save(dest/'config.json',dict(model='BindCraft', stages=['AF2 hallucination','MPNN_sol','AF2 reprediction','Rosetta FastRelax'],
         source='Nature Methods, Supplementary Table 1', target_settings='input/input.json',
         run_config=None, generated_count=None, stage='published selected designs'))
    ids = Counter((r['Target'],r['DesignName']) for r in rows)
    seqs = Counter(r['Sequence'] for r in rows)
    matches = defaultdict(list)
    models = set()
    for f in archive.infolist():
        p = Path(f.filename)
        if p.suffix.lower() != '.pdb' or '__MACOSX' in p.parts or p.name.startswith('.'):
            continue
        if not re.fullmatch(r'[A-Za-z0-9._-]+',p.name) or p.name in models:
            raise ValueError(f'Unsafe or duplicated model {p.name}')
        models.add(p.name)
        data = archive.read(f)
        (out/'models'/p.name).write_bytes(data)
        c = chains(data)
        for chain,seq in c.items():
            if seq in seqs and len(c)>1:
                matches[seq].append((f.filename,chain,sorted(set(c)-{chain})))
    counts, used, missing = Counter(),set(), Counter()
    with (out/'candidates.csv').open('w',newline='',encoding='utf8') as cf, (out/'scores.csv').open('w',newline='',encoding='utf8') as sf:
        w = csv.writer(cf)
        sw = csv.writer(sf)
        w.writerow([*rows[0],'link_status','archive_member','binder_chain','other_chains','possible_matches'])
        sw.writerow(['source_slug','release_id','input_id','design_id','structure_id','score_id','value','direction','unit','scope'])
        for r in rows:
            t,d,s = (r[k] for k in ['Target','DesignName','Sequence'])
            opts = matches[s]
            member = chain = others = ''
            if not t or not d or not s or len(s)!=int(r['Length']):
                status = 'invalid'
            elif ids[t,d]>1:
                status = 'duplicate_id'
            elif not opts:
                status = 'unmatched'
            elif len(opts)>1 or seqs[s]>1:
                status = 'ambiguous'
            elif norm(Path(opts[0][0]).stem.split('_')[0]) != norm(t):
                status = 'target_review'
            else:
                status = 'sequence_target_match'
                member,chain,other = opts[0]
                others = json.dumps(other)
                used.add(Path(member).name)
            counts[status]+=1
            w.writerow([*r.values(),status,member,chain,others,json.dumps(opts)])
            for k,v in r.items():
                if not v.strip():
                    missing[k]+=1
                    continue
                m = re.fullmatch(r'(?:average|mean|[1-5])?(iptm|plddt|ipae)',norm(k))
                if not m or ids[t,d]!=1:
                    continue
                try:
                    if not math.isfinite(float(v)):
                        continue
                except ValueError:
                    continue
                sw.writerow([*KEY,t,d,'',k,v,'lower' if m[1]=='ipae' else 'higher',
                             'source_scale' if m[1]=='ipae' else 'dimensionless','design'])
                counts['score_values']+=1
    report = dict(status='pending_evidence',rows=len(rows),targets=len(targets),models=len(models),
                  supplement_text_available=bool(pdftext),
                  binding=dict(Counter(r['Binding'] or 'unknown' for r in rows)),
                  counts=dict(counts),unlinked_models=sorted(models-used),missing_cells=dict(missing),
                  targets_without_table_context=[i['input_id'] for i in settings if not i['table_1_candidates']],
                  verified_structure_scores=0)
    save(dest/'audit.json',report)
    return report


def collect():
    root = Path(os.environ.get('BINDER_DATA_ROOT') or DEFAULT_ROOT).expanduser().resolve()
    dest = root.joinpath(*KEY)
    print(f'Collecting {KEY[0]} into {dest}', flush=True)
    raw = dest/'raw'
    raw.mkdir(parents=True,exist_ok=True)
    files = {}
    failures = []
    for name,meta in S['files'].items():
        try:
            fetch(raw/name,meta)
        except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
            failures.append(f'{name}: {exc}')
            continue
        files[Path(name).suffix]=raw/name
    if failures:
        sys.exit('\n'.join(failures + [
            f'Kept {len(files)} verified files in {raw}. Rerun to fill missing files.',
            f'Offline option: place the project bindcraft2025.zip in {PROJECT} or set BINDCRAFT_ARCHIVE.'
        ]))
    if shutil.which('pdftotext'):
        pdftext = subprocess.check_output(['pdftotext','-layout',str(files['.pdf']),'-']).decode()
    elif (dest/'input/supplement.txt').is_file():
        pdftext = (dest/'input/supplement.txt').read_text(encoding='utf8')
    else:
        print('Warning: PDF saved but table extraction skipped. Install poppler-utils and rerun.', file=sys.stderr)
        pdftext = ''
    with files['.csv'].open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    with zipfile.ZipFile(files['.zip']) as z:
        if sum(f.file_size for f in z.infolist())>256*1024**2 or z.testzip():
            sys.exit('Invalid or oversized archive')
        report = process(rows,z,pdftext,dest)
    print(dest/'audit.json',report['counts'])
    if (len(rows),report['targets'],report['models'])!=(212,13,212) or not report['counts'].get('score_values'):
        sys.exit('Unexpected release or score schema, inspect audit and raw columns')


def main():
    parser = argparse.ArgumentParser(description='Collect BindCraft into BINDER_DATA_ROOT or the project data/ directory.')
    parser.add_argument('--test', action='store_true', help='run offline sample tests only')
    parser.add_argument('--cluster', action='store_true', help=argparse.SUPPRESS)  # Old job scripts
    if parser.parse_args().test:
        sys.exit(subprocess.call([sys.executable, '-B', str(Path(__file__).with_name('test_collect.py'))]))
    try:
        collect()
    except OSError as exc:
        sys.exit(f'{KEY[0]}: {exc}')


if __name__=='__main__':
    main()
