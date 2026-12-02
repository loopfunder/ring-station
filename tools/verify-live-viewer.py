"""Optional headless interaction check for a running Pages-layout preview."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
pages = json.loads((root/'test/fixtures/station-activity.json').read_text())
index = json.loads((root/'modules/index.json').read_text())
brief = next(s for s in index['open'] if s['id'] == 'm004')
geometry = json.loads((root/'test/fixtures/modules/m004.json').read_text())
history = {'project':'ring-station','truncated':False,'items':[
    {'item_id':'m004','accepted_at':'2026-12-01T18:23:24Z','removed_at':'2026-12-01T18:24:28Z','handle':'~pilot-builder'},
    {'item_id':'m001','accepted_at':'2026-12-01T19:00:00Z','removed_at':None,'handle':'crew'}]}
fake_presence = """
export async function join(project,opts) {
  window.joins=(window.joins||0)+1;
  opts.onChange({enabled:true,count:2,selfKey:'self',visitors:[
    {key:'peer',x:100,y:0,handle:'crew'}, {key:'self',x:0,y:0}]});
  return {active:true, move:p=>{window.lastPoint=p; document.documentElement.dataset.peerSlot=p.slot||'';}, leave:()=>window.leaves=(window.leaves||0)+1};
}
"""
def run(p, url, executable, width):
    # Each width gets its own renderer and isolated browser state.
    browser = p.chromium.launch(headless=True, executable_path=executable, args=[
        '--use-gl=angle','--use-angle=swiftshader-webgl','--enable-unsafe-swiftshader'])
    try:
        reduced = width == 375
        page = browser.new_page(viewport={'width':width,'height':900}, reduced_motion='reduce' if reduced else 'no-preference')
        page.set_default_timeout(25000)
        expect.set_options(timeout=25000)
        errors, calls, local, unexpected = [], [], [], []
        state = {'page':'claim','built':False,'offline':False}
        page.on('pageerror',lambda e: errors.append(str(e)))
        def intercept(route):
            req = route.request
            parsed = urlparse(req.url)
            if parsed.netloc == urlparse(url).netloc:
                local.append(parsed.path)
                if parsed.path.endswith('/modules/index.json') and state['built']:
                    entry = dict(index['modules'][0],id='m004',file='modules/m004.json',title=brief['title'])
                    return route.fulfill(json={**index,'modules':[*index['modules'],entry],
                        'open':[s for s in index['open'] if s['id']!='m004']})
                if parsed.path.endswith('/modules/m004.json'):
                    return route.fulfill(json=geometry)
                return route.continue_()
            headers = {'Access-Control-Allow-Origin':'*'}
            if parsed.netloc == 'loopfunder.com' and req.method == 'GET':
                if parsed.path == '/js/world-presence.js':
                    return route.fulfill(body=fake_presence,content_type='text/javascript',headers=headers)
                action = parse_qs(parsed.query).get('action',[''])[0]
                calls.append((action,parse_qs(parsed.query).get('since')))
                if action == 'timeline': return route.fulfill(json=history,headers=headers)
                if action == 'activity':
                    if state['offline']: return route.abort()
                    return route.fulfill(json=pages[state['page']],headers=headers)
            unexpected.append(req.url)
            return route.abort()
        page.route('**/*',intercept)
        if reduced:
            page.add_init_script("""const orig=HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext=function(type,...args){
                return type.includes('webgl') ? null : orig.call(this,type,...args);
              };""")
        page.goto(url+'#atlas')
        el = page.locator
        expect(el('#progress')).to_have_attribute('data-ready','true')
        expect(el('#view-mode')).to_contain_text('Berth map' if reduced else '3D view')
        site = el('[data-berth=m004]')
        expect(site).to_have_accessible_name(re.compile('Claimed by ~pilot-builder'))
        expect(el('#activity-list')).to_contain_text('Claimed by ~pilot-builder')
        if reduced:
            assert page.evaluate('window.joins || 0') == 0
            el('#people').click()
        expect(el('#people-count')).to_have_text('2 people here')
        expect(el('#orbit-map .visitor')).to_have_count(1)
        site.focus(); site.press('Enter')
        expect(el('#slot-card')).to_contain_text('Claimed by ~pilot-builder')
        expect(el('#slot-card a')).to_have_count(0)
        expect(el('html')).to_have_attribute('data-peer-slot','m004')
        assert page.evaluate('Math.hypot(lastPoint.x,lastPoint.y) > 149')
        el('#people').click()
        expect(el('#orbit-map .visitor')).to_have_count(0)
        assert page.evaluate('window.leaves') == 1
        for slot,tier,minutes in [('m005','starter',6),('m014','standard',15),('m024','showcase',30)]:
            target = el('[data-berth='+slot+']')
            target.click() if slot=='m005' else (target.focus(),target.press('Space'))
            expect(el('#slot-card a')).to_have_attribute('href','https://loopfunder.com/help-build/ring-station?claim='+slot)
            expect(el('#slot-card')).to_contain_text(tier)
            expect(el('#slot-card')).to_contain_text(str(minutes)+' min')
            assert el('#slot-card img').evaluate('e=>e.complete && e.naturalWidth>0')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        def refresh():
            # Exercise the same stop/resume lifecycle as backgrounding a page.
            page.evaluate("""async () => {Object.defineProperty(document,'hidden',{configurable:true,value:true});
               document.dispatchEvent(new Event('visibilitychange'));
               Object.defineProperty(document,'hidden',{configurable:true,value:false});
               document.dispatchEvent(new Event('visibilitychange'));}""")
        state['page']='submit';refresh()
        expect(site).to_have_attribute('data-state','submitted')
        expect(el('#activity-list')).to_contain_text('Being checked')
        state['page']='accept';refresh()
        expect(site).to_have_attribute('data-state','accepted')
        state['built']=True;state['offline']=True;refresh()
        expect(site).to_have_attribute('data-state','built')
        expect(el('#activity-list')).to_contain_text('Placed by ~pilot-builder')
        assert el('#modules a[href="#m004"]').count() == 1
        site.focus();site.press('Enter')
        expect(el('#detail')).to_be_visible()
        el('#cutaway').click()
        expect(el('#cutaway')).to_have_attribute('aria-pressed','true')
        el('#overview').click()
        state['page']='remove';state['offline']=False;refresh()
        expect(site).to_have_attribute('data-state','open')
        state['built']=False;refresh()
        # A removed berth with its brief republished becomes claimable again.
        expect(site).to_have_attribute('data-state','open')
        page.emulate_media(reduced_motion='reduce')
        el('#replay').click()
        expect(el('#replay-panel')).to_have_attribute('data-ready','true')
        expect(el('#replay-event')).to_contain_text('0 installed')
        scrub=el('#scrubber'); steps=int(scrub.get_attribute('max'))
        scrub.focus(); scrub.press('End')
        expect(el('#replay-event')).to_contain_text(str(len(index['modules']))+' installed')
        scrub.press('Home')
        # The public replay never shows a withdrawn module or a removal label.
        for _ in range(steps):
            scrub.press('ArrowRight')
            assert 'Removed' not in el('#replay-event').inner_text()
            assert el('#orbit-map [data-state=historical]').count() == 0
        el('#speed').select_option('4');el('#play').click();el('#play').click()
        el('#speed').select_option('16')
        el('#back-live').click()
        expect(el('#replay')).to_be_focused()
        expect(site).to_have_attribute('data-state','open')
        el('#replay').click()
        expect(el('#replay-panel')).to_have_attribute('data-ready','true')
        assert len([a for a,_ in calls if a=='timeline'])==1
        assert any(cursor for a,cursor in calls if a=='activity')
        assert all(path.startswith('/ring-station/') for path in local)
        assert not unexpected,unexpected
        assert not errors,errors
        assert not re.search(r'\b(token|Sokoban)\b|!',el('body').inner_text(),re.I)
        # The published survey and walkable decks must survive the viewer integration.
        page.goto(url)
        featured = min(index['modules'],key=lambda module:(module['tier'] != 'showcase',module['id']))
        expect(el('#scene-title')).to_have_text(featured['title'])
        el('#walk-mode').click()
        expect(el('#walk-plan')).to_be_visible()
        expect(el('#walk-status')).to_contain_text('Cell 1 of')
        el('#next-cell').click()
        expect(el('#walk-status')).to_contain_text('Cell 2 of')
        el('#hull-mode').click()
        expect(el('#walk-plan')).to_be_hidden()
        el('a[href="./src/dock-survey.html"]').click()
        expect(el('#title')).to_have_text('Terminator Crane Dock')
        expect(el('#metrics')).to_contain_text('hull shapes')
        if not reduced:
            expect(el('#world')).to_have_attribute('data-engine',re.compile('three[.]js r'),timeout=90000)
        expect(el('#caption')).to_contain_text('Rendered plate' if reduced else 'Drag to orbit')
        for view,heading in [('gantries','At the jib tip'),('deck','At suit level'),('exterior','Along the terminator')]:
            el('[data-view='+view+']').click()
            expect(el('#note-title')).to_have_text(heading)
            if reduced:
                assert el('#still').evaluate('e=>e.complete && e.naturalWidth>0')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors,errors
        assert not unexpected,unexpected
        print(width,'px passed ·', '2D, reduced motion' if reduced else 'WebGL, motion enabled',flush=True)
    finally:
        browser.close()

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('url');parser.add_argument('--browser')
    args=parser.parse_args()
    with sync_playwright() as p:
        for width in (375,1440): run(p,args.url,args.browser,width)
