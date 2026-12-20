// The inbox panel: the answer sentence and one card per thing that needs you, as monitor.py
// words them. All text but the panel's own chrome comes from the worker (monitor.py --json).
import {
  atom,
  Badge,
  Button,
  Callout,
  Card,
  Code,
  env,
  Heading,
  plugin,
  read,
  RelativeTime,
  Row,
  set,
  settings,
  shell,
  Skeleton,
  Stack,
  Text,
  type PanelContext
} from 'orca'
import type { InboxCard, InboxCardText, InboxResult, Lang } from './protocol'

const UI = {
  en: {
    refresh: 'Refresh',
    loading: 'Reading the monitor…',
    error: 'Could not read the monitor',
    demo: 'Demo data',
    updated: 'Updated',
    paste: 'Paste into a terminal:'
  },
  'zh-TW': {
    refresh: '重新整理',
    loading: '正在讀取 monitor…',
    error: '讀不到 monitor',
    demo: '示範資料',
    updated: '更新於',
    paste: '貼到終端機執行：'
  }
} as const

/** Orca's UI language, unless the plugin setting picks one. */
export function langFor(setting: unknown, locale: string): Lang {
  if (setting === 'en' || setting === 'zh-TW') return setting
  return /^zh\b/i.test(locale) ? 'zh-TW' : 'en'
}

const result = atom<InboxResult | null>(null)
const busy = atom(false)
const lang = atom<Lang>('en')

async function load(force: boolean): Promise<void> {
  set(busy, true)
  try {
    set(result, await plugin.request('inbox.get', { force, lang: read(lang) }, { timeoutMs: 120_000 }))
  } catch (e) {
    set(result, { ok: false, error: (e as Error).message, fetchedAt: Date.now() })
  } finally {
    set(busy, false)
  }
}

export function setup(ctx: PanelContext): void {
  set(lang, langFor('auto', env.locale))
  ctx.subscriptions.push(plugin.on('inbox.changed', (payload) => set(result, payload)))
  ctx.subscriptions.push(
    settings.onDidChange(({ key }) => {
      if (key === 'language') void settings.get('language').then((v) => set(lang, langFor(v, env.locale)))
    })
  )
  // Load at once in Orca's language; the language setting, when it answers, only re-words.
  void load(false)
  void settings
    .get('language')
    .then((v) => set(lang, langFor(v, env.locale)))
    .catch((e: Error) => console.warn(`settings.get(language): ${e.message}`))
}

function ActionCard({ card, text }: { card: InboxCard; text: InboxCardText }) {
  const t = UI[read(lang)]
  const who = card.target ? `${card.bot} → ${card.target}` : card.bot
  const work = text.title ? `${text.ref} · ${text.title}` : text.ref
  return (
    <Card title={text.kind_label} description={`${text.ago} · ${who}`}>
      <Stack gap="sm">
        <Text weight="medium">{work}</Text>
        <Text muted size="sm">
          {text.reason}
        </Text>
        {card.link ? (
          <Row>
            <Button icon="open-external" tone="accent" onPress={() => shell.openExternal(card.link as string)}>
              {text.verb}
            </Button>
          </Row>
        ) : card.command ? (
          <Stack gap="xs">
            <Text size="xs" muted>
              {`${text.verb} · ${t.paste}`}
            </Text>
            <Code>{card.command}</Code>
          </Stack>
        ) : (
          <Badge>{text.verb}</Badge>
        )}
      </Stack>
    </Card>
  )
}

export default function Panel() {
  const t = UI[read(lang)]
  const r = read(result)
  const loading = read(busy)
  const header = (
    <Row justify="between">
      {r?.ok && r.demo ? <Badge tone="warning">{t.demo}</Badge> : <Text muted size="xs">{' '}</Text>}
      <Button size="sm" variant="ghost" icon="refresh" disabled={loading} onPress={() => load(true)}>
        {t.refresh}
      </Button>
    </Row>
  )
  if (!r) {
    return (
      <Stack gap="md">
        {header}
        <Skeleton lines={3} label={t.loading} />
      </Stack>
    )
  }
  if (!r.ok) {
    return (
      <Stack gap="md">
        {header}
        <Callout tone="warning" title={t.error} icon="warning">
          <Text size="sm">{r.error}</Text>
        </Callout>
      </Stack>
    )
  }
  const text = r.inbox.text[read(lang)]
  return (
    <Stack gap="md">
      {header}
      <Stack gap="xs">
        <Heading level={1}>{text.answer}</Heading>
        <Text muted size="sm">
          {text.sub}
        </Text>
      </Stack>
      {r.inbox.cards.map((card, i) => (
        <ActionCard card={card} text={text.cards[i]} />
      ))}
      <Text muted size="xs">
        {t.updated} <RelativeTime at={r.fetchedAt} />
      </Text>
    </Stack>
  )
}
