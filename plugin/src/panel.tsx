// The inbox panel: does anything need you, and which first? The answer and the cards are worded
// by monitor.py (--json); this file only lays them out in Orca's components and theme.
import {
  atom,
  Badge,
  Box,
  Button,
  Callout,
  Code,
  CodeView,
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
  Tab,
  Tabs,
  Text,
  type PanelContext
} from 'orca'
import type { FullPage, Inbox, InboxCard, InboxCardText, InboxResult, Lang, Spend, SpendResult, TeamState } from './protocol'
import { ageInReason, clock, errorHint, fill, langFor, repeats, SETTINGS_PATH, statementPage, UI, webLink, worthLink } from './text'

export { langFor } from './text'

const result = atom<InboxResult | null>(null)
const busy = atom(false)
const lang = atom<Lang>('en')
/** Whether the read uses demo data; null until the worker says (the loading note depends on it). */
const demoMode = atom<boolean | null>(null)
/** Seconds the current first read has taken, once it is slower than usual; null otherwise. */
const slowFor = atom<number | null>(null)
/** When the first read counts as slow. */
const SLOW_MS = 20_000
/** Which tab is shown, remembered between runs; the spend tab reads only once it is shown. */
const tab = atom<'inbox' | 'spend'>('tab', 'inbox', { persist: 'plugin' })
const spendResult = atom<SpendResult | null>(null)
const spendBusy = atom(false)

/** The spend tab's read (`monitor.py --json --spend`): its own request and its own, longer timeout. */
async function loadSpend(force: boolean): Promise<void> {
  if (read(spendBusy)) return
  set(spendBusy, true)
  try {
    set(spendResult, await plugin.request('spend.get', { force }, { timeoutMs: 120_000 }))
  } catch (e) {
    set(spendResult, { ok: false, error: (e as Error).message, fetchedAt: Date.now() })
  } finally {
    set(spendBusy, false)
  }
}

async function load(force: boolean): Promise<void> {
  set(busy, true)
  const started = Date.now()
  const slow = setTimeout(() => set(slowFor, Math.round((Date.now() - started) / 1000)), SLOW_MS)
  try {
    set(result, await plugin.request('inbox.get', { force, lang: read(lang) }, { timeoutMs: 120_000 }))
  } catch (e) {
    set(result, { ok: false, error: (e as Error).message, fetchedAt: Date.now() })
  } finally {
    clearTimeout(slow)
    set(slowFor, null)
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
  if (read(tab) === 'spend') void loadSpend(false)
  void plugin
    .request('inbox.mode')
    .then((m) => set(demoMode, m.demo))
    .catch(() => undefined)
  void settings
    .get('language')
    .then((v) => set(lang, langFor(v, env.locale)))
    .catch((e: Error) => console.warn(`settings.get(language): ${e.message}`))
}

/** What the card's one action is. A monitor without `action` (older) had two: a link opened, else a view command. */
export function actionOf(card: InboxCard): NonNullable<InboxCard['action']> {
  if (card.action) return card.action
  return webLink(card.link) ? 'open_link' : card.command ? 'copy_view' : 'none'
}

/** The action says what it does, and the plugin does none of it: a link opens a page, a command is shown to
 *  select and run (Orca cannot copy with a click). A question's command opens the chat that owns it and answers
 *  nothing; a nudge or unblock's command messages the bot, so the owner fills in `<your message>`. The link of a
 *  card with a command stays as a second, plain button. */
function Action({ card, text }: { card: InboxCard; text: InboxCardText }) {
  const t = UI[read(lang)]
  const action = actionOf(card)
  const command = action === 'copy_view' || action === 'copy_chat' || action === 'copy_message' ? card.command : null
  const link = action === 'copy_view' || action === 'none' ? null : webLink(card.link)
  if (!link && !command) return <Badge>{text.verb}</Badge>
  return (
    <Stack gap="xs">
      {command ? (
        <Stack gap="xs">
          <Text size="xs" weight="medium">
            {fill(t.selectCommand, { verb: text.verb })}
          </Text>
          <Code block>{command}</Code>
          {text.action_hint ? (
            <Text size="xs" muted>
              {text.action_hint}
            </Text>
          ) : null}
        </Stack>
      ) : null}
      {link ? (
        <Row>
          <Button
            icon="open-external"
            variant={action === 'open_link' ? 'solid' : 'outline'}
            tone="accent"
            size="sm"
            tooltip={action === 'open_link' && text.action_hint ? text.action_hint : t.openHint}
            onPress={() => shell.openExternal(link)}
          >
            {t.openLink}
          </Button>
        </Row>
      ) : null}
    </Stack>
  )
}

function ActionCard({ card, text, first, demo }: { card: InboxCard; text: InboxCardText; first: boolean; demo: boolean }) {
  const t = UI[read(lang)]
  // Demo data is never coloured like a real alarm.
  const urgent = first && !demo
  const who = card.target ? `${card.bot} → ${card.target}` : card.bot
  const work = text.title ? `${text.ref} · ${text.title}` : text.ref
  return (
    <Box border={urgent ? 'danger' : true} radius="md" padding="sm" background="card" direction="column" gap="xs">
      <Row justify="between" align="center" gap="xs" wrap>
        <Badge tone={demo ? 'neutral' : first ? 'danger' : 'warning'}>{text.kind_label}</Badge>
        {ageInReason(text.ago, text.reason) ? null : (
          <Text size="xs" muted>
            {text.ago}
          </Text>
        )}
      </Row>
      {first ? (
        <Text size="xs" tone={urgent ? 'danger' : undefined} weight="semibold">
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

/** One row of a folded section: the title wraps, the reason sits on its own line, nothing is cut. */
function Row3({ icon, title, reason, meta }: { icon: 'bell' | 'warning' | 'play' | 'pause' | 'agent' | 'check' | 'refresh'; title: string; reason?: string; meta?: string }) {
  return (
    <ListItem icon={icon}>
      <Stack gap="none">
        <Text size="sm" weight="medium">
          {title}
        </Text>
        {reason ? <Text size="sm">{reason}</Text> : null}
        {meta ? (
          <Text size="xs" muted>
            {meta}
          </Text>
        ) : null}
      </Stack>
    </ListItem>
  )
}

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
  const spinTitle = titles.spinning ?? fill(UI[l].spinning, { n: String(spinning.length) })
  return (
    <Stack gap="xs">
      {spinning.length ? (
        <Collapsible title={spinTitle}>
          <List label={spinTitle}>
            {spinning.map((row, i) => {
              const tx = (text.spinning ?? [])[i]
              return tx ? <Row3 icon="refresh" title={`${row.bot} · ${work(tx)}`} reason={tx.reason} meta={tx.ago} /> : null
            })}
          </List>
        </Collapsible>
      ) : null}
      {attention.length ? (
        <Collapsible title={titles.attention}>
          <List label={titles.attention}>
            {attention.map((row, i) => {
              const tx = (text.attention ?? [])[i]
              if (!tx) return null
              const label = repeats(tx.kind_label, tx.reason) ? '' : tx.kind_label
              return <Row3 icon="warning" title={`${row.bot} · ${work(tx)}`} reason={tx.reason} meta={joinParts(label, tx.ago)} />
            })}
          </List>
        </Collapsible>
      ) : null}
      {done.length ? (
        <Collapsible title={titles.done}>
          <List label={titles.done}>
            {done.map((row, i) => {
              const tx = (text.done_today ?? [])[i]
              return tx ? <Row3 icon="check" title={`${row.bot} · ${work(tx)}`} meta={tx.ago} /> : null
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
                <Row3
                  icon={STATE_ICON[row.state] ?? 'agent'}
                  title={`${row.name} · ${tx.state_label}`}
                  reason={joinParts(tx.paused_label, tx.doing)}
                  meta={joinParts(tx.counts, tx.ago)}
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
      <Row gap="sm" align="center" wrap>
        <Button icon="open-external" variant="outline" size="sm" tooltip={t.fullPageHint} onPress={() => shell.openExternal(url)}>
          {t.fullPage}
        </Button>
        <Text size="xs" muted>
          {url}
        </Text>
      </Row>
    )
  }
  if (page?.kind === 'file') {
    return (
      <Stack gap="xs">
        <Text size="xs" muted>
          {t.fullPageFile}
        </Text>
        {/* CodeView wraps a long path instead of scrolling its tail out of sight. */}
        <CodeView code={page.path} wrap />
      </Stack>
    )
  }
  return (
    <Text size="sm">{fill(t.fullPageNone, { path: SETTINGS_PATH[l] })}</Text>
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
    </Stack>
  )
}

/** Demo data says so on its first line, so it never passes for a real alarm. */
function DemoLine() {
  const l = read(lang)
  const t = UI[l]
  return (
    <Row gap="xs" align="center" wrap>
      <Badge tone="neutral">{t.demo}</Badge>
      <Text size="xs">{fill(t.demoHint, { path: SETTINGS_PATH[l] })}</Text>
    </Row>
  )
}

/** The first read: the "about 10 s" note only for real data (demo is instant), and a plain
 *  warning once it takes longer than usual. */
export function Loading({ l, demo, slow }: { l: Lang; demo: boolean | null; slow: number | null }) {
  const t = UI[l]
  return (
    <Stack gap="md">
      <Row gap="sm" align="center">
        <Spinner label={t.loading} labelHidden />
        <Text weight="medium">{t.loading}</Text>
      </Row>
      {demo === false ? (
        <Text size="sm" muted>
          {t.loadingHint}
        </Text>
      ) : null}
      {slow !== null ? (
        <Text size="sm" tone="warning">
          {fill(t.slow, { n: String(slow) })}
        </Text>
      ) : null}
    </Stack>
  )
}

export default function Panel() {
  const t = UI[read(lang)]
  return (
    <Tabs
      label={t.tabs}
      value={read(tab)}
      onChange={(value) => {
        const next = value === 'spend' ? 'spend' : 'inbox'
        set(tab, next)
        if (next === 'spend' && !read(spendResult)) void loadSpend(false)
      }}
    >
      <Tab value="inbox" label={t.tabInbox} icon="bell">
        <InboxView />
      </Tab>
      <Tab value="spend" label={t.tabSpend}>
        <SpendView />
      </Tab>
    </Tabs>
  )
}

/** "Open the full statement": the --serve address's statement in the browser, the static file to
 *  open by hand, or where to set it up. */
function StatementAction({ page, label }: { page: FullPage | undefined; label: string }) {
  const l = read(lang)
  const t = UI[l]
  const target = statementPage(page, l)
  if (target.kind === 'url') {
    const url = target.url
    return (
      <Row gap="sm" align="center" wrap>
        <Button icon="open-external" variant="outline" size="sm" tooltip={t.statementOpenHint} onPress={() => shell.openExternal(url)}>
          {label}
        </Button>
        <Text size="xs" muted>
          {url}
        </Text>
      </Row>
    )
  }
  if (target.kind === 'file') {
    return (
      <Stack gap="xs">
        <Text size="xs" muted>
          {t.statementFile}
        </Text>
        <CodeView code={target.path} wrap />
      </Stack>
    )
  }
  return <Text size="sm">{fill(t.statementNone, { path: SETTINGS_PATH[l] })}</Text>
}

function SpendFooter({ r }: { r: SpendResult | null }) {
  const t = UI[read(lang)]
  return (
    <Row justify="between" align="center" gap="xs">
      <Text size="xs" muted>
        {r ? fill(t.updated, { time: clock(r.fetchedAt) }) : ' '}
      </Text>
      {read(spendBusy) ? (
        <Spinner label={t.spendLoading} labelHidden />
      ) : (
        <IconButton icon="refresh" label={t.refresh} tooltip={t.refresh} variant="ghost" size="sm" onPress={() => loadSpend(true)} />
      )}
    </Row>
  )
}

/** The headline, the four key numbers and the things worth a look, as monitor.py words them.
 *  The first screen answers "how much, and is anything worth a look": headline, the worth-a-look
 *  count and the way to the full statement come before the key numbers and the cards. */
function SpendNumbers({ spend, pending, page }: { spend: Spend; pending: boolean; page: FullPage | undefined }) {
  const l = read(lang)
  const t = UI[l]
  const text = spend.text[l]
  return (
    <Stack gap="md">
      <Box border radius="md" padding="sm" background="card" direction="column" gap="xs">
        <Row gap="xs" align="center" wrap>
          <Text size="xs" muted>
            {text.period}
          </Text>
          {pending ? <Badge tone="warning">{t.notFinal}</Badge> : null}
        </Row>
        <Heading level={1}>{text.headline}</Heading>
        {text.unpriced ? <Text size="sm">{text.unpriced}</Text> : null}
        {text.parts ? <Text size="sm">{text.parts}</Text> : null}
        <Text size="xs" muted>
          {text.range}
        </Text>
        {text.warnings.map((w) => (
          <Text size="xs" tone="warning">
            {w}
          </Text>
        ))}
        <Text size="sm" weight="medium">
          {text.worth_head}
        </Text>
      </Box>
      <StatementAction page={page} label={t.statementOpen} />
      <Stack gap="xs">
        {text.kpis.map((k, i) => (
          <Box border radius="sm" padding="sm" direction="column" gap="none">
            <Row justify="between" align="center" gap="xs" wrap>
              <Text size="xs" muted>
                {k.label}
              </Text>
              {spend.kpis[i]?.state === 'not_evaluated' ? <Badge tone="neutral">{t.notChecked}</Badge> : null}
            </Row>
            <Text weight="semibold">{k.value}</Text>
            {k.note ? (
              <Text size="xs" muted>
                {k.note}
              </Text>
            ) : null}
          </Box>
        ))}
      </Stack>
      <Stack gap="xs">
        <Heading level={2}>{text.worth_head}</Heading>
        {text.worth_sub ? (
          <Text size="xs" muted>
            {text.worth_sub}
          </Text>
        ) : null}
        {text.worth.map((w, i) => (
          <Box border radius="sm" padding="sm" direction="column" gap="xs">
            <Row gap="xs" align="center" wrap>
              <Badge tone="neutral">{w.label}</Badge>
              {w.span ? (
                <Text size="xs" muted>
                  {w.span}
                </Text>
              ) : null}
            </Row>
            <Text size="sm" weight="semibold">
              {joinParts(w.who, w.amount)}
            </Text>
            {w.work ? <Text size="sm">{w.work}</Text> : null}
            {w.evidence.length ? (
              <Collapsible title={fill(t.evidence, { n: String(w.evidence.length) })}>
                <List label={w.label}>
                  {w.evidence.map((x) => (
                    <ListItem>
                      <Text size="xs">{x}</Text>
                    </ListItem>
                  ))}
                </List>
              </Collapsible>
            ) : null}
            <WorthLink page={page} period={spend.period} anchor={spend.worth[i]?.anchor ?? ''} />
          </Box>
        ))}
        {text.not_evaluated.length ? (
          <Stack gap="xs">
            <Text size="xs" weight="medium">
              {t.notChecked}
            </Text>
            {text.not_evaluated.map((x) => (
              <Text size="xs" muted>
                {x}
              </Text>
            ))}
          </Stack>
        ) : null}
      </Stack>
    </Stack>
  )
}

/** "View in statement" on a worth-a-look card: that card in the served statement. Only a web
 *  address can be opened from Orca; without one the tab's statement action says where to look. */
function WorthLink({ page, period, anchor }: { page: FullPage | undefined; period: string | null; anchor: string }) {
  const l = read(lang)
  const t = UI[l]
  const url = worthLink(page, l, period, anchor)
  if (!url) return null
  return (
    <Row>
      <Button icon="open-external" variant="ghost" size="sm" tooltip={t.worthViewHint} onPress={() => shell.openExternal(url)}>
        {t.worthView}
      </Button>
    </Row>
  )
}

/** The spend tab. Pending, error and "no spend" are said as states, never as final numbers. */
export function SpendView() {
  const l = read(lang)
  const t = UI[l]
  const r = read(spendResult)
  if (!r) {
    return (
      <Stack gap="md">
        <Row gap="sm" align="center">
          <Spinner label={t.spendLoading} labelHidden />
          <Text weight="medium">{t.spendLoading}</Text>
        </Row>
        <Text size="sm" muted>
          {t.spendLoadingHint}
        </Text>
      </Stack>
    )
  }
  if (!r.ok) {
    return (
      <Stack gap="md">
        <Callout tone="danger" title={t.spendErrorTitle} icon="error">
          <Stack gap="sm">
            <Text size="sm">{errorHint(r.error, l, true)}</Text>
            <Row>
              <Button icon="refresh" size="sm" onPress={() => loadSpend(true)} disabled={read(spendBusy)}>
                {t.retry}
              </Button>
            </Row>
          </Stack>
        </Callout>
        <Box background="muted" radius="sm" padding="sm" direction="column" gap="xs">
          <Text size="xs" muted weight="medium">
            {t.details}
          </Text>
          <Text size="xs">{r.error}</Text>
        </Box>
      </Stack>
    )
  }
  const demo = r.demo ? <DemoLine /> : null
  if (!r.spend) {
    return (
      <Stack gap="md">
        <Callout tone="neutral" title={t.spendMissingTitle} icon="info">
          <Text size="sm">{t.spendMissing}</Text>
        </Callout>
        <SpendFooter r={r} />
      </Stack>
    )
  }
  const text = r.spend.text[l]
  if (r.spend.status !== 'ok') {
    return (
      <Stack gap="md">
        {demo}
        <Callout tone="warning" title={t.spendStateTitle} icon="warning">
          <Stack gap="sm">
            <Text size="sm">{text.state}</Text>
            <Row>
              <Button icon="refresh" size="sm" onPress={() => loadSpend(true)} disabled={read(spendBusy)}>
                {t.retry}
              </Button>
            </Row>
          </Stack>
        </Callout>
        <StatementAction page={r.page} label={text.open_statement || t.statementFallback} />
        <SpendFooter r={r} />
      </Stack>
    )
  }
  const pending = r.spend.pending.total > 0
  return (
    <Stack gap="md">
      {demo}
      {pending ? (
        <Callout tone="warning" title={t.spendPendingTitle} icon="warning">
          <Stack gap="sm">
            <Text size="sm">{text.collecting}</Text>
            <Row>
              <Button icon="refresh" size="sm" onPress={() => loadSpend(true)} disabled={read(spendBusy)}>
                {t.retry}
              </Button>
            </Row>
          </Stack>
        </Callout>
      ) : null}
      <SpendNumbers spend={r.spend} pending={pending} page={r.page} />
      <SpendFooter r={r} />
    </Stack>
  )
}

function InboxView() {
  const l = read(lang)
  const t = UI[l]
  const r = read(result)
  if (!r) return <Loading l={l} demo={read(demoMode)} slow={read(slowFor)} />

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
        <Box background="muted" radius="sm" padding="sm" direction="column" gap="xs">
          <Text size="xs" muted weight="medium">
            {t.details}
          </Text>
          <Text size="xs">{r.error}</Text>
        </Box>
      </Stack>
    )
  }
  const text = r.inbox.text[l]
  if (r.inbox.count === 0) {
    return (
      <Stack gap="md">
        {r.demo ? <DemoLine /> : null}
        <EmptyState icon="check" title={text.answer} description={text.sub} />
        <Sections inbox={r.inbox} />
        <FullPageAction page={r.page} />
        <Footer r={r} />
      </Stack>
    )
  }
  return (
    <Stack gap="md">
      <Box
        border={r.demo ? true : 'danger'}
        background={r.demo ? 'muted' : 'danger'}
        radius="md"
        padding="sm"
        direction="column"
        gap="xs"
      >
        {r.demo ? <DemoLine /> : null}
        <Heading level={1}>{text.answer}</Heading>
        <Text size="sm">{text.sub}</Text>
      </Box>
      {r.inbox.cards.some((c) => ['copy_view', 'copy_chat', 'copy_message'].includes(actionOf(c))) ? (
        <Text size="xs" muted>
          {t.copyHint}
        </Text>
      ) : null}
      <Stack gap="sm">
        {r.inbox.cards.map((card, i) => {
          const cardText = text.cards[i]
          return cardText ? <ActionCard card={card} text={cardText} first={i === 0} demo={r.demo} /> : null
        })}
      </Stack>
      <Sections inbox={r.inbox} />
      <FullPageAction page={r.page} />
      <Footer r={r} />
    </Stack>
  )
}
