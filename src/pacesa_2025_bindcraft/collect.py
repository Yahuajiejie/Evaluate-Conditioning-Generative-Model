"""Retrospective import of the Nature supplement and Zenodo v3."""
import argparse, csv, hashlib, json, math, os, re, shutil, subprocess, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path

S = json.loads(Path(__file__).with_name('source.json').read_text())
AA = dict(zip("ALA ARG ASN ASP CYS GLN GLU GLY HIS ILE LEU LYS MET PHE PRO SER THR TRP TYR VAL".split(), "ARNDCQEGHILKMFPSTWYV"))
KEY = [S['source_slug'], S['release_id']]


def norm(s):
    return re.sub('[^a-z0-9]', '', s.lower())


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


def fetch(path, meta):
    def valid(f):
        return f.stat().st_size == meta['bytes'] and hashlib.sha256(f.read_bytes()).hexdigest() == meta['sha256']
    if path.exists():
        if not valid(path):
            raise ValueError(f'Invalid existing file {path}')
        return
    part = path.with_suffix('.part')
    staged = os.environ.get('BINDCRAFT_ARCHIVE')
    if staged:
        source = Path(staged).resolve(strict=True)
        if Path(os.environ['BINDER_MOUNT']).resolve() not in source.parents:
            raise ValueError('Staged zip must be on cluster mount')
        folder = 'archives' if path.suffix=='.zip' else 'supplementary'
        with zipfile.ZipFile(source) as z:
            member = z.getinfo(f'bindcraft2025/{folder}/{path.name}')
            if member.file_size != meta['bytes']:
                raise ValueError(member.filename)
            part.write_bytes(z.read(member))
        if not valid(part):
            raise ValueError(f'Checksum failed: {path.name}')
        part.replace(path)
        return
    for resume in [True, False]:
        args = ['curl','-q','-fLsS','--proto','=https','--retry','4','--limit-rate','3M',
                '--max-filesize',str(meta['bytes']),'-o',str(part)]
        if resume and part.exists() and part.stat().st_size < meta['bytes']:
            args += ['-C','-']
        result = subprocess.run(args+[meta['url']])
        if not result.returncode and valid(part):
            part.replace(path)
            return
    raise ValueError(f'Download or checksum failed: {path}')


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
                  binding=dict(Counter(r['Binding'] or 'unknown' for r in rows)),
                  counts=dict(counts),unlinked_models=sorted(models-used),missing_cells=dict(missing),
                  targets_without_table_context=[i['input_id'] for i in settings if not i['table_1_candidates']],
                  verified_structure_scores=0)
    save(dest/'audit.json',report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cluster',action='store_true')
    args = parser.parse_args()
    if not args.cluster:
        print(*KEY, 'preview only',S['estimated_bytes'],'bytes',*S['files'],sep='\n')
        return
    root = Path(os.environ.get('BINDER_DATA_ROOT',''))
    mount = Path(os.environ.get('BINDER_MOUNT',''))
    if not (sys.platform.startswith('linux') and root.is_absolute() and mount.is_absolute()
            and mount.resolve()!=Path('/') and mount.is_mount() and mount.resolve() in (root.resolve(),*root.resolve().parents)
            and root.is_dir() and os.access(root,os.W_OK) and shutil.disk_usage(root).free>512*1024**2):
        sys.exit('Require writable Linux cluster root on BINDER_MOUNT and >512 MiB free')
    if not all(shutil.which(c) for c in ['curl','pdftotext']):
        sys.exit('Install curl and poppler-utils')
    dest = root.joinpath(*KEY)
    raw = dest/'raw'
    raw.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,meta in S['files'].items():
        fetch(raw/name,meta)
        files[Path(name).suffix]=raw/name
    pdftext = subprocess.check_output(['pdftotext','-layout',str(files['.pdf']),'-']).decode()
    with files['.csv'].open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    with zipfile.ZipFile(files['.zip']) as z:
        if sum(f.file_size for f in z.infolist())>256*1024**2 or z.testzip():
            sys.exit('Invalid or oversized archive')
        report = process(rows,z,pdftext,dest)
    print(dest/'audit.json',report['counts'])
    if (len(rows),report['targets'],report['models'])!=(212,13,212) or not report['counts'].get('score_values'):
        sys.exit('Unexpected release or score schema, inspect audit and raw columns')


if __name__=='__main__':
    main()
