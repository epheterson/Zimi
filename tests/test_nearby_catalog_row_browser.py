"""The Catalog shows a nearby Zimi's files with the details its feed carried,
and a catalog row that a nearby device also holds names it as a source.

Run: pytest tests/test_nearby_catalog_row_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from tests.kit_almanac_corners_browser import base  # noqa: E402,F401

_RUN = """async () => {
  const rows = {
    'zimi-attic': [
      {file: 'wikipedia_en_all_nopic_2025-03.zim', name: 'wikipedia_en_all_nopic', title: 'Wikipedia',
       size_bytes: 3.2e9, date: '2025-03-01', language: 'eng', flavour: 'nopic', article_count: 6500000,
       torrent_url: 'http://10.9.8.5:8899/torrent/x'},
      {file: 'poems_fr_all_maxi_2024-11.zim', name: 'poems_fr_all_maxi', title: 'Poemes',
       size_bytes: 4.2e7, date: '2024-11-01', language: 'fra', flavour: 'maxi', article_count: 1234}
    ]
  };
  _manageProbe = Promise.resolve();
  window._canPollManage = () => true;
  const asJson = d => Promise.resolve({ok: true, json: () => Promise.resolve(d)});
  const fake = url => url.indexOf('/manage/peers/list') >= 0
    ? asJson({list: rows[decodeURIComponent(url.split('peer=')[1])]})
    : asJson({peers: [{name: 'zimi-attic'}]});
  window.authedFetch = fake; window.manageFetch = fake;
  _peersLoadedAt = 0;
  await _loadPeerData();
  const items = [{name: 'wikipedia_en_all', title: 'Wikipedia', installed: false,
                  download_url: 'https://e.org/wikipedia_en_all_nopic_2025-03.zim', size_bytes: 3.2e9}];
  _enrichCatalogPeers(items);
  const host = document.createElement('div');
  host.innerHTML = _peerHint(items[0]) + _nearbyPeerSectionHtml();
  document.body.appendChild(host);
  const pill = host.querySelector('[data-source="nearby"]');
  const sec = host.querySelector('.featured-section');
  return {pill: !!pill, pillTitle: pill && pill.title, section: sec ? sec.textContent : ''};
}"""


def test_nearby_rows_show_feed_details_and_the_pill_names_the_source(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_context(viewport={"width": 390, "height": 700}, service_workers="block").new_page()
        pg.goto(base + "/")
        pg.wait_for_function("() => typeof communityIcon === 'function'", timeout=60000)
        pg.add_script_tag(url=base + "/static/manage.js")
        pg.wait_for_function("() => typeof _loadPeerData === 'function'", timeout=60000)
        got = pg.evaluate(_RUN)
        br.close()
    assert got["pill"], got
    assert "Fastest" in got["pillTitle"], got
    # The peer-only row reads its feed details; the matched one is the pill.
    assert "Poemes" in got["section"], got
    assert "1,234" in got["section"] or "1234" in got["section"], got
    assert "2024-11-01" in got["section"], got
    assert "Full" in got["section"], got
    assert "Wikipedia" not in got["section"], got
