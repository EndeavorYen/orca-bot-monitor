// The inbox panel: does anything need you, and which first? The answer and the cards are worded
// by monitor.py (--json); this file only lays them out in Orca's components and theme.
import {
  atom,
  Badge,
  Box,
  Button,
  Callout,
  Code,
  Collapsible,
  EmptyState,
  env,
  Heading,
  IconButton,
  List,
  ListItem,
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
import type { FullPage, Inbox, InboxCard, InboxCardText, InboxResult, Lang, TeamState } from './protocol'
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

const STATE_ICON: Record<TeamState, 'bell' | 'warning' | 'play' | 'pause' | 'agent'> = {
  act: 'bell',
  warn: 'warning',
  working: 'play',
  waiting: 'pause',
  idle: 'agent'
}

const work = (x: { ref: string; title: string }) => (x.title ? `${x.ref} · ${x.title}` : x.ref)
const joinParts = (...parts: string[]) => parts.filter(Boolean).join(' · ')

/** Keep an eye on, done today, team (and spinning once monitor.py has it), folded like the web inbox.
 *  An older monitor.py without these lists shows none of them. */
function Sections({ inbox }: { inbox: Inbox }) {
  const l = read(lang)
  const text = inbox.text[l]
  const titles = text.sections
  if (!titles) return null
  const attention = inbox.attention ?? []
  const done = inbox.done_today ?? []
  const team = inbox.team ?? []
  const spinning = Array.isArray(inbox.spinning) ? inbox.spinning : []
  return (
    <Stack gap="xs">
      {spinning.length ? (
        <Collapsible title={titles.spinning ?? fill(UI[l].spinning, { n: String(spinning.length) })}>
          <List label={titles.spinning ?? UI[l].spinning}>
            {spinning.map((row, i) => {
              const tx = (text.spinning ?? [])[i]
              return tx ? <ListItem icon="refresh" title={`${row.bot} · ${work(tx)}`} description={joinParts(tx.reason, tx.ago)} /> : null
            })}
          </List>
        </Collapsible>
      ) : null}
      {attention.length ? (
        <Collapsible title={titles.attention}>
          <List label={titles.attention}>
            {attention.map((row, i) => {
              const tx = (text.attention ?? [])[i]
              return tx ? (
                <ListItem icon="warning" title={`${row.bot} · ${work(tx)}`} description={joinParts(tx.kind_label, tx.reason, tx.ago)} />
              ) : null
            })}
          </List>
        </Collapsible>
      ) : null}
      {done.length ? (
        <Collapsible title={titles.done}>
          <List label={titles.done}>
            {done.map((row, i) => {
              const tx = (text.done_today ?? [])[i]
              return tx ? <ListItem icon="check" title={`${row.bot} · ${work(tx)}`} description={tx.ago} /> : null
            })}
          </List>
        </Collapsible>
      ) : null}
      <Collapsible title={titles.team}>
        {team.length ? (
          <List label={titles.team}>
            {team.map((row, i) => {
              const tx = (text.team ?? [])[i]
              return tx ? (
                <ListItem
                  icon={STATE_ICON[row.state] ?? 'agent'}
                  title={`${row.name} · ${tx.state_label}`}
                  description={joinParts(tx.paused_label, tx.doing, tx.counts, tx.ago)}
                />
              ) : null
            })}
          </List>
        ) : (
          <Text size="sm" muted>
            {titles.team_empty}
          </Text>
        )}
      </Collapsible>
    </Stack>
  )
}

/** "Open full page": a web address opens in the browser; a file path is shown to open by hand;
 *  nothing configured says where to set it. */
function FullPageAction({ page }: { page: FullPage | undefined }) {
  const l = read(lang)
  const t = UI[l]
  if (page?.kind === 'url') {
    const url = page.url
    return (
      <Row>
        <Button icon="open-external" variant="outline" size="sm" tooltip={t.fullPageHint} onPress={() => shell.openExternal(url)}>
          {t.fullPage}
        </Button>
      </Row>
    )
  }
  if (page?.kind === 'file') {
    return (
      <Stack gap="xs">
        <Text size="xs" muted>
          {t.fullPageFile}
        </Text>
        <Text size="xs" weight="medium">
          {page.path}
        </Text>
      </Stack>
    )
  }
  return (
    <Text size="xs" muted>
      {fill(t.fullPageNone, { path: SETTINGS_PATH[l] })}
    </Text>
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
          <Text size="xs">{r.error}</Text>
        </Stack>
      </Stack>
    )
  }
  const text = r.inbox.text[l]
  if (r.inbox.count === 0) {
    return (
      <Stack gap="md">
        <EmptyState icon="check" title={text.answer} description={text.sub} />
        <Sections inbox={r.inbox} />
        <FullPageAction page={r.page} />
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
      <Sections inbox={r.inbox} />
      <FullPageAction page={r.page} />
      <Footer r={r} />
    </Stack>
  )
}
