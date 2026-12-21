// `orca plugin check` renders the panel once per scenario with the worker on a stand-in host.
// The worker really runs `python monitor.py --demo --json` (demo data only).
import { defineCheck } from 'orca/testing'

export default defineCheck({
  demoEn: { settings: { demo: true, language: 'en' } },
  demoZh: { settings: { demo: true, language: 'zh-TW' } },
  // The spend tab (it was the last tab shown): the worker runs `monitor.py --demo --json --spend`.
  spendEn: { settings: { demo: true, language: 'en' }, persisted: { plugin: { tab: 'spend' } } },
  spendZh: { settings: { demo: true, language: 'zh-TW' }, persisted: { plugin: { tab: 'spend' } } }
})
