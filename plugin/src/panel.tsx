// The inbox panel: does anything need you, and which first? The answer and the cards are worded
// by monitor.py (--json); this file only lays them out in Orca's components and theme.
import {
  atom,
  Badge,
  Box,
  Button,
  Callout,
  Code,
  EmptyState,
  env,
  Heading,
  IconButton,
  plugin,
  read,
  Row,
  set,
  settings,
  shell,
  Spinner,
  Stack,
  Text,
  type PanelContext
} from 'orca'
import type { InboxCard, InboxCardText, InboxResult, Lang } from './protocol'
import { clock, errorHint, fill, langFor, SETTINGS_PATH, UI } from './text'

export { langFor } from './text'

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

function Action({ card, text }: { card: InboxCard; text: InboxCardText }) {
  const t = UI[read(lang)]
  if (card.link) {
    const link = card.link
    return (
      <Row>
        <Button icon="open-external" variant="solid" tone="accent" size="sm" tooltip={t.openHint} onPress={() => shell.openExternal(link)}>
          {fill(t.open, { verb: text.verb })}
        </Button>
      </Row>
    )
  }
  if (card.command) {
    return (
      <Stack gap="xs">
        <Text size="xs" weight="medium">
          {fill(t.runInTerminal, { verb: text.verb })}
        </Text>
        <Code block>{card.command}</Code>
      </Stack>
    )
  }
  return <Badge>{text.verb}</Badge>
}

function ActionCard({ card, text, first }: { card: InboxCard; text: InboxCardText; first: boolean }) {
  const t = UI[read(lang)]
  const who = card.target ? `${card.bot} → ${card.target}` : card.bot
  const work = text.title ? `${text.ref} · ${text.title}` : text.ref
  return (
    <Box border={first ? 'danger' : true} radius="md" padding="sm" background="card" direction="column" gap="xs">
      <Row justify="between" align="center" gap="xs" wrap>
        <Badge tone={first ? 'danger' : 'warning'}>{text.kind_label}</Badge>
        <Text size="xs" muted>
          {text.ago}
        </Text>
      </Row>
      {first ? (
        <Text size="xs" tone="danger" weight="semibold">
          {t.startHere}
        </Text>
      ) : null}
      <Text weight="semibold">{work}</Text>
      <Text size="sm" muted>
        {who}
      </Text>
      <Text size="sm">{text.reason}</Text>
      <Action card={card} text={text} />
    </Box>
  )
}

function Footer({ r }: { r: InboxResult | null }) {
  const t = UI[read(lang)]
  const loading = read(busy)
  return (
    <Stack gap="xs">
      <Row justify="between" align="center" gap="xs">
        <Text size="xs" muted>
          {r ? fill(t.updated, { time: clock(r.fetchedAt) }) : ' '}
        </Text>
        {loading ? (
          <Spinner label={t.loading} labelHidden />
        ) : (
          <IconButton icon="refresh" label={t.refresh} tooltip={t.refresh} variant="ghost" size="sm" onPress={() => load(true)} />
        )}
      </Row>
      {r?.ok && r.demo ? (
        <Text size="xs" muted>
          <Badge tone="neutral">{t.demo}</Badge> {fill(t.demoHint, { path: SETTINGS_PATH[read(lang)] })}
        </Text>
      ) : null}
    </Stack>
  )
}

export default function Panel() {
  const l = read(lang)
  const t = UI[l]
  const r = read(result)
  if (!r) {
    return (
      <Stack gap="md">
        <Row gap="sm" align="center">
          <Spinner label={t.loading} labelHidden />
          <Text weight="medium">{t.loading}</Text>
        </Row>
        <Text size="sm" muted>
          {t.loadingHint}
        </Text>
      </Stack>
    )
  }
  if (!r.ok) {
    return (
      <Stack gap="md">
        <Callout tone="danger" title={t.errorTitle} icon="error">
          <Stack gap="sm">
            <Text size="sm">{errorHint(r.error, l)}</Text>
            <Row>
              <Button icon="refresh" size="sm" onPress={() => load(true)} disabled={read(busy)}>
                {t.retry}
              </Button>
            </Row>
          </Stack>
        </Callout>
        <Stack gap="xs">
          <Text size="xs" muted>
            {t.details}
          </Text>
          <Code block>{r.error}</Code>
        </Stack>
      </Stack>
    )
  }
  const text = r.inbox.text[l]
  if (r.inbox.count === 0) {
    return (
      <Stack gap="md">
        <EmptyState icon="check" title={text.answer} description={text.sub} />
        <Footer r={r} />
      </Stack>
    )
  }
  return (
    <Stack gap="md">
      <Box border="danger" background="danger" radius="md" padding="sm" direction="column" gap="xs">
        <Heading level={1}>{text.answer}</Heading>
        <Text size="sm">{text.sub}</Text>
      </Box>
      <Stack gap="sm">
        {r.inbox.cards.map((card, i) => (
          <ActionCard card={card} text={text.cards[i]} first={i === 0} />
        ))}
      </Stack>
      {r.inbox.cards.some((c) => !c.link && c.command) ? (
        <Text size="xs" muted>
          {t.copyHint}
        </Text>
      ) : null}
      <Footer r={r} />
    </Stack>
  )
}
