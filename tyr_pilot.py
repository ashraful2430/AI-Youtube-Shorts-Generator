"""Two fixed, hash-authorized Tyr drafts. No API, approval or publishing path."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from compliance import production_blockers
from shorts_generator.local import studio_events as studio


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def validate(root, cfg, run, plans):
    if why := production_blockers('tyr-gameplay', root, production_route='tyr_bounded_pilot'):
        raise ValueError('; '.join(why))
    pilot = cfg['pilot']
    if (pilot.get('max_outputs') != 2 or pilot.get('unrestricted_production') is not False
            or pilot.get('authorized') is not True or pilot.get('human_approval_required') is not True
            or cfg.get('automatic_publishing') is not False or cfg.get('automatic_submission') is not False):
        raise ValueError('Two-draft-only authorization required')
    if run != (root / pilot['run']).resolve() or not run.is_relative_to(root / 'work/runs'):
        raise ValueError('Run outside bounded authorization')
    if set(plans) != {'01', '02'} or set(pilot['plan_sha256']) != set(plans):
        raise ValueError('Exactly the two fixed slots required')
    for slot, path in plans.items():
        if path.parent != run / 'plans' or digest(path) != pilot['plan_sha256'][slot]:
            raise ValueError('Edit plan differs from authorized plan')
        plan = json.loads(path.read_text())
        src = (root / plan['source']).resolve()
        if not src.is_relative_to(run / 'input') or digest(src) != plan['source_sha256']:
            raise ValueError('Source differs from reviewed footage')
        spans = plan['segments']
        if not spans or any(not 0 <= a < b for a, b in spans) or any(b > c for (_, b), (c, _) in zip(spans, spans[1:])):
            raise ValueError('Repeated, reversed or invalid source intervals')
        if not 15 <= sum(b-a for a,b in spans) <= 35:
            raise ValueError('Pilot duration outside 15-35 seconds')
        if plan.get('opening_reviewed') is not True:
            raise ValueError('Opening evidence required')
    expected = {f'tyr-pilot-{slot}.mp4' for slot in plans}
    if any(p.name not in expected for p in (run/'polished').glob('*.mp4')):
        raise ValueError('Unexpected pilot output; audit before rendering')
    # Never count a retry as permission to introduce a third concept or output path.
    run_records = list((root/'work/runs').glob('*/run.json')) + list((root/'campaigns/tyr-gameplay/work/runs').glob('*/run.json'))
    for p in run_records:
        meta = json.loads(p.read_text(encoding='utf-8-sig'))
        if meta.get('campaign') == 'tyr-gameplay' and p.parent != run and any((p.parent/'polished').glob('*.mp4')):
            raise ValueError('Existing Tyr output outside this bounded run')
    registry = json.loads((root/'campaigns/tyr-gameplay/config/clips.json').read_text())
    if any(c.get('id') not in {'tyr-pilot-01','tyr-pilot-02'} for c in registry):
        raise ValueError('Existing campaign drafts need reconciliation')
    if any(c.get('export') and (root/c['export']).resolve() != run/'polished'/(c['id']+'.mp4') for c in registry):
        raise ValueError('Registered pilot output is outside its fixed slot')


def render(root, run, slot, plan):
    duration = sum(b-a for a,b in plan['segments'])
    target = run/'polished'/f'tyr-pilot-{slot}.mp4'
    if target.exists():
        raise ValueError('Existing finished draft is immutable')
    temp = run/'temp'/f'pilot-{slot}'
    temp.mkdir(exist_ok=True)
    partial = temp/'render.partial.mp4'
    cmd=['ffmpeg','-nostdin','-y','-hide_banner','-loglevel','warning','-filter_complex_threads','1']
    filters=[]
    for n,(a,b) in enumerate(plan['segments']):
        cmd += ['-threads','2','-ss',str(a),'-t',str(b-a),'-i',str(root/plan['source'])]
        filters += [f'[{n}:v]setpts=PTS-STARTPTS,fps=30,scale=1080:608,setsar=1[v{n}]',f'[{n}:a]asetpts=PTS-STARTPTS[a{n}]']
    count=len(plan['segments'])
    cmd += ['-loop','1','-i',str(run/'input/Tyr_Logo_FullLogo_White_Horizontal.png')]
    filters += [''.join(f'[v{n}][a{n}]' for n in range(count))+f'concat=n={count}:v=1:a=1[game][audio]',
                '[game]pad=1080:1920:0:550:color=0x0D111A[base]',
                f'[{count}:v]scale=260:-2[logo]', '[base][logo]overlay=80:105:shortest=1[brand]']
    # Fonts and captions use files: no shell or filter-expression interpolation from prose.
    for font in ('Inter-Bold.ttf','BigShouldersDisplay-Black.ttf'):
        dest=temp/font
        if not dest.exists():shutil.copyfile(run/'input'/font,dest)
    texts=[{'text':'Ad | Paid Tyr promotion','start':0,'end':duration,'y':125,'size':29,'font':'Inter-Bold.ttf','color':'0xE7E7FF'},
           {'text':plan['hook'],'start':0,'end':duration-3,'y':340,'size':82,'font':'BigShouldersDisplay-Black.ttf','color':'0xE7E7FF'},
           *plan['captions'],
           {'text':'Check out Tyr on Steam.','start':duration-3,'end':duration,'y':1400,'size':54,'font':'Inter-Bold.ttf','color':'0x99F7FF'}]
    chain='[brand]drawbox=x=0:y=546:w=1080:h=4:color=0x99F7FF:t=fill'
    for n,t in enumerate(texts):
        (temp/f'text-{n}.txt').write_text(t['text'],encoding='utf-8')
        x='(w-text_w)/2' if n else '620'
        chain+=f",drawtext=fontfile='{t.get('font','Inter-Bold.ttf')}':textfile='text-{n}.txt':expansion=none:fontcolor={t.get('color','0xE7E7FF')}:fontsize={t.get('size',44)}:x={x}:y={t.get('y',1240)}:enable='between(t,{t['start']},{t['end']})'"
    filters += [chain+'[video]', '[audio]volume=0.85,alimiter=limit=0.89:level=false[outaudio]']
    (temp/'filter.txt').write_text(';\n'.join(filters))
    cmd += ['-filter_complex',';'.join(filters),'-map','[video]','-map','[outaudio]','-t',str(duration),'-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(partial)]
    studio.stage('Rendering',f'Bounded Tyr pilot {slot}; existing original gameplay audio',str(target))
    studio.render_ffmpeg(cmd,temp,duration)
    subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-i',str(partial),'-f','null','-'],check=True)
    if target.exists():raise ValueError('Output appeared during render; refusing replacement')
    partial.rename(target)
    cursor=0;pieces=[]
    for a,b in plan['segments']:
        pieces.append({'source_start':a,'source_end':b,'output_start':cursor,'output_end':cursor+b-a,'role':'story'});cursor+=b-a
    studio.save_render(run,target,{'duration_s':duration,'pieces':pieces,'tracks':{'hook':[{'start':0,'length':duration-3,'name':plan['hook']}],'captions':[{'start':t['start'],'length':t['end']-t['start'],'name':t['text']} for t in texts],'sfx':[]}})
    return target


def main():
    root=Path(__file__).resolve().parent.parent
    config=root/'campaigns/tyr-gameplay/config/campaign.json'
    cfg=json.loads(config.read_text())
    run=(root/cfg['pilot']['run']).resolve()
    plans={slot:run/'plans'/f'pilot-{slot}.json' for slot in ('01','02')}
    validate(root,cfg,run,plans)
    lock=run/'pilot.lock'
    with lock.open('x') as f:f.write(str(os.getpid()))
    heavy=root/'cache/HEAVY-LOCK'
    heavy_owned=False
    try:
        heavy.parent.mkdir(exist_ok=True)
        with heavy.open('x') as f:f.write(f'tyr-pilot pid {os.getpid()}')
        heavy_owned=True
        ledger_path=run/'pilot-ledger.json'
        ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
        with studio.job(root,'Tyr two-draft pilot',run.name):
            for slot,path in plans.items():
                validate(root,cfg,run,plans)
                out=run/'polished'/f'tyr-pilot-{slot}.mp4'
                if slot in ledger and ledger[slot]['plan_sha256'] != digest(path):raise ValueError('Slot plan changed')
                if out.exists():
                    if slot not in ledger or ledger[slot].get('sha256') != digest(out):raise ValueError('Existing output needs recovery audit')
                    continue
                if shutil.disk_usage(root).free<8*1024**3:raise ValueError('Insufficient disk reserve')
                ledger[slot]={'plan_sha256':digest(path),'state':'reserved'}
                ledger_path.write_text(json.dumps(ledger,indent=2))
                result=render(root,run,slot,json.loads(path.read_text()))
                ledger[slot].update(state='pending_human_review',sha256=digest(result),file=str(result.relative_to(root)))
                ledger_path.write_text(json.dumps(ledger,indent=2))
            studio.stage('Review drafts ready','Two fixed outputs; no approval or publication performed')
    finally:
        cfg=json.loads(config.read_text());cfg['production_allowed']=False
        cfg['production_hold_reason']='V62 bounded render session ended. Review-only; human approval and unresolved compliance gates remain.'
        cfg['pilot']['finished_outputs']=len(list((run/'polished').glob('tyr-pilot-*.mp4')))
        config.write_text(json.dumps(cfg,indent=2))
        if heavy_owned:heavy.unlink()
        lock.unlink()


if __name__=='__main__':main()
