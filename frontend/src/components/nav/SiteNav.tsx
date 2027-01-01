// Header navigation: inline Europe links on wide screens, one dropdown menu per group
// otherwise, a ⌘K command palette, and the grouped mobile sheet. Site map and matching
// logic live in lib/nav.ts (unit-tested); this file is presentation and focus handling.
import { Link, useNavigate, useRouterState } from '@tanstack/react-router'
import {
  Activity,
  BarChart2,
  Box,
  Calculator,
  ChevronDown,
  CornerDownLeft,
  DollarSign,
  Factory,
  Flame,
  Globe,
  Menu,
  Newspaper,
  Search,
  ShieldCheck,
  Target,
  TrendingUp,
  Wind,
  X,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { createElement, useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react'
import { activeItem, cycleIndex, itemsOf, NAV_GROUPS, searchNav, type NavGroupId, type NavItem } from '@/lib/nav'
import { cn } from '@/lib/utils'

const ICONS: Record<string, LucideIcon> = {
  '/brief': Newspaper,
  '/gas': Flame,
  '/power': Zap,
  '/generation': Wind,
  '/spreads': TrendingUp,
  '/prices': DollarSign,
  '/imbalance': Activity,
  '/us-gas': Globe,
  '/us-power': BarChart2,
  '/us-plants': Factory,
  '/pricing': Calculator,
  '/vol-surface': Box,
  '/hedge': ShieldCheck,
  '/track-record': Target,
}
/** Route icon. createElement on a module-level map: no component is created during render. */
function NavIcon({ to, className }: { to: string; className?: string }) {
  return createElement(ICONS[to] ?? Globe, { className, 'aria-hidden': true })
}

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

function usePathname(): string {
  return useRouterState({ select: (s) => s.location.pathname })
}


// ---------------------------------------------------------------- desktop

export function DesktopNav() {
  const pathname = usePathname()
  const current = activeItem(pathname)
  // An open menu remembers the path it was opened on, so any navigation closes it by
  // derivation, with no effect and no extra render.
  const [menu, setMenu] = useState<{ group: NavGroupId; path: string } | null>(null)
  const openGroup = menu?.path === pathname ? menu.group : null
  const setOpenGroup = useCallback(
    (g: NavGroupId | null) => setMenu(g ? { group: g, path: pathname } : null),
    [pathname],
  )

  return (
    <nav aria-label="Main" className="hidden sm:flex items-center gap-1 min-w-0">
      {/* Europe: the core dashboards, inline when there is room */}
      <div className="hidden xl:flex items-center gap-0.5">
        {itemsOf('EU').map((item) => (
          <InlineLink key={item.to} item={item} />
        ))}
      </div>
      <div className="xl:hidden">
        <GroupMenu group="EU" current={current} openGroup={openGroup} setOpenGroup={setOpenGroup} />
      </div>
      <span className="mx-1 h-4 w-px bg-border shrink-0" aria-hidden="true" />
      <GroupMenu group="US" current={current} openGroup={openGroup} setOpenGroup={setOpenGroup} />
      <GroupMenu group="Tools" current={current} openGroup={openGroup} setOpenGroup={setOpenGroup} />
    </nav>
  )
}

function InlineLink({ item }: { item: NavItem }) {
  return (
    <Link
      to={item.to}
      title={item.desc}
      className="flex shrink-0 items-center gap-1.5 whitespace-nowrap px-2.5 py-1.5 rounded text-sm outline-none focus-visible:ring-2 focus-visible:ring-primary/60 text-muted-foreground hover:text-foreground hover:bg-secondary/60 transition-colors [&.active]:text-primary [&.active]:bg-primary/10 [&.active]:font-medium"
    >
      <NavIcon to={item.to} className="w-3.5 h-3.5 shrink-0" />
      <span>{item.label}</span>
    </Link>
  )
}

function GroupMenu({
  group,
  current,
  openGroup,
  setOpenGroup,
}: {
  group: NavGroupId
  current: NavItem | null
  openGroup: NavGroupId | null
  setOpenGroup: (g: NavGroupId | null) => void
}) {
  const meta = NAV_GROUPS.find((g) => g.id === group)!
  const items = itemsOf(group)
  const open = openGroup === group
  const inGroup = current?.group === group
  const menuId = useId()
  const rootRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const itemRefs = useRef<(HTMLAnchorElement | null)[]>([])
  const pendingFocus = useRef<number | null>(null)

  const openAt = useCallback(
    (index: number | null) => {
      if (open) {
        // already rendered: the open effect will not run again, so focus now
        if (index != null) itemRefs.current[index]?.focus()
        return
      }
      pendingFocus.current = index
      setOpenGroup(group)
    },
    [group, open, setOpenGroup],
  )
  const close = useCallback(
    (refocus: boolean) => {
      setOpenGroup(null)
      if (refocus) triggerRef.current?.focus()
    },
    [setOpenGroup],
  )

  // focus the requested item once the menu has rendered
  useEffect(() => {
    if (open && pendingFocus.current != null) {
      itemRefs.current[pendingFocus.current]?.focus()
      pendingFocus.current = null
    }
  }, [open])

  // outside pointer closes
  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpenGroup(null)
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [open, setOpenGroup])

  const onTriggerKey = (e: ReactKeyboardEvent) => {
    if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      openAt(0)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      openAt(items.length - 1)
    } else if (e.key === 'Escape' && open) {
      close(true)
    }
  }

  const onMenuKey = (e: ReactKeyboardEvent) => {
    const i = itemRefs.current.findIndex((el) => el === document.activeElement)
    const focus = (k: number) => itemRefs.current[k]?.focus()
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      focus(cycleIndex(i, 1, items.length))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      focus(cycleIndex(i < 0 ? 0 : i, -1, items.length))
    } else if (e.key === 'Home') {
      e.preventDefault()
      focus(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      focus(items.length - 1)
    } else if (e.key === 'Escape') {
      e.preventDefault()
      close(true)
    } else if (e.key === 'Tab') {
      setOpenGroup(null)
    }
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => (open ? close(false) : openAt(null))}
        onPointerEnter={(e) => {
          // menubar behaviour: with one menu open, hovering another switches to it
          if (e.pointerType === 'mouse' && openGroup != null && !open) setOpenGroup(group)
        }}
        onKeyDown={onTriggerKey}
        className={cn(
          'flex items-center gap-1.5 whitespace-nowrap px-2.5 py-1.5 rounded text-sm transition-colors outline-none focus-visible:ring-2 focus-visible:ring-primary/60',
          inGroup ? 'text-primary bg-primary/10 font-medium' : 'text-muted-foreground hover:text-foreground hover:bg-secondary/60',
          open && !inGroup && 'text-foreground bg-secondary/60',
        )}
      >
        <span>{meta.short}</span>
        {inGroup && current && (
          <>
            <span className="text-primary/50" aria-hidden="true">/</span>
            <span>{current.label}</span>
          </>
        )}
        <ChevronDown className={cn('w-3.5 h-3.5 transition-transform', open && 'rotate-180')} aria-hidden="true" />
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label={meta.heading}
          onKeyDown={onMenuKey}
          className="absolute left-0 top-full mt-1.5 w-80 rounded-lg border border-border bg-card p-1.5 shadow-2xl z-[1100]"
        >
          <p className="px-2.5 pt-1 pb-1.5 text-[10px] font-medium uppercase tracking-wider text-muted-foreground/60">
            {meta.heading}
          </p>
          {items.map((item, k) => {
            const active = current?.to === item.to
            return (
              <Link
                key={item.to}
                to={item.to}
                role="menuitem"
                tabIndex={-1}
                ref={(el) => {
                  itemRefs.current[k] = el
                }}
                aria-current={active ? 'page' : undefined}
                onClick={() => setOpenGroup(null)}
                className={cn(
                  'flex items-start gap-3 rounded-md px-2.5 py-2 outline-none transition-colors',
                  'hover:bg-secondary/70 focus-visible:bg-secondary/70',
                  active && 'bg-primary/10',
                )}
              >
                <span
                  className={cn(
                    'mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border',
                    active ? 'text-primary border-primary/40' : 'text-muted-foreground',
                  )}
                >
                  <NavIcon to={item.to} className="w-3.5 h-3.5" />
                </span>
                <span className="min-w-0">
                  <span className={cn('block text-sm', active ? 'text-primary font-medium' : 'text-foreground')}>
                    {item.label}
                  </span>
                  <span className="block text-xs text-muted-foreground">{item.desc}</span>
                </span>
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- command palette

export function SearchButton({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="Search pages"
      className="flex items-center gap-2 rounded-md border border-border bg-background/40 px-2 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-primary/60 text-muted-foreground hover:text-foreground hover:border-muted-foreground/40 transition-colors"
    >
      <Search className="w-3.5 h-3.5" aria-hidden="true" />
      <span className="hidden md:inline">Jump to</span>
      <kbd className="hidden md:inline font-mono text-[10px] rounded border border-border px-1 py-px">
        {isMac ? '⌘K' : 'Ctrl K'}
      </kbd>
    </button>
  )
}

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const current = activeItem(usePathname())
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState(0)
  const results = useMemo(() => searchNav(query), [query])
  const listId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const returnFocus = useRef<Element | null>(null)
  const navigated = useRef(false)

  // restore focus on dismiss only: after a navigation the old trigger is stale context
  useEffect(() => {
    returnFocus.current = document.activeElement
    inputRef.current?.focus()
    return () => {
      if (!navigated.current && returnFocus.current instanceof HTMLElement) returnFocus.current.focus()
    }
  }, [])

  const go = (item: NavItem | undefined) => {
    if (!item) return
    navigated.current = true
    onClose()
    navigate({ to: item.to })
  }

  const onKey = (e: ReactKeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setIndex((i) => cycleIndex(i, 1, results.length))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setIndex((i) => cycleIndex(i, -1, results.length))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      go(results[index])
    } else if (e.key === 'Escape') {
      e.preventDefault()
      onClose()
    }
  }

  // group headings only when browsing the full list; a filtered list is ranked, not grouped
  const browsing = query.trim() === ''

  return (
    <div
      className="fixed inset-0 z-[2000] flex items-start justify-center bg-black/60 backdrop-blur-[2px] px-4 pt-[12vh]"
      onPointerDown={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Jump to a page"
        className="w-full max-w-lg overflow-hidden rounded-xl border border-border bg-card shadow-2xl"
      >
        <div className="flex items-center gap-2 border-b border-border px-3">
          <Search className="w-4 h-4 text-muted-foreground shrink-0" aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setIndex(0)
            }}
            onKeyDown={onKey}
            placeholder="Jump to a dashboard or tool..."
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={results[index] ? `${listId}-${index}` : undefined}
            aria-autocomplete="list"
            className="h-11 w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground outline-none"
          />
          <kbd className="font-mono text-[10px] text-muted-foreground rounded border border-border px-1 py-px">Esc</kbd>
        </div>
        <ul id={listId} role="listbox" aria-label="Pages" className="max-h-[50vh] overflow-y-auto p-1.5">
          {results.length === 0 && (
            <li className="px-3 py-6 text-center text-sm text-muted-foreground">No page matches "{query}".</li>
          )}
          {results.map((item, k) => {
            const heading =
              browsing && (k === 0 || results[k - 1].group !== item.group)
                ? NAV_GROUPS.find((g) => g.id === item.group)?.heading
                : null
            const selected = k === index
            return (
              <li key={item.to} role="presentation">
                {heading && (
                  <p className="px-2.5 pt-2 pb-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground/60">
                    {heading}
                  </p>
                )}
                <div
                  id={`${listId}-${k}`}
                  role="option"
                  aria-selected={selected}
                  onPointerMove={() => setIndex(k)}
                  onClick={() => go(item)}
                  className={cn(
                    'flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-2',
                    selected && 'bg-secondary/80',
                  )}
                >
                  <NavIcon to={item.to} className={cn('w-4 h-4 shrink-0', selected ? 'text-primary' : 'text-muted-foreground')} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm text-foreground">
                      {item.label}
                      {current?.to === item.to && <span className="ml-2 text-xs text-primary">current</span>}
                    </span>
                    <span className="block truncate text-xs text-muted-foreground">{item.desc}</span>
                  </span>
                  {selected && <CornerDownLeft className="w-3.5 h-3.5 text-muted-foreground shrink-0" aria-hidden="true" />}
                </div>
              </li>
            )
          })}
        </ul>
        <div className="flex items-center gap-4 border-t border-border px-3 py-2 text-[11px] text-muted-foreground">
          <span><kbd className="font-mono">↑↓</kbd> move</span>
          <span><kbd className="font-mono">↵</kbd> open</span>
          <span><kbd className="font-mono">/</kbd> or <kbd className="font-mono">{isMac ? '⌘K' : 'Ctrl K'}</kbd> anywhere</span>
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- mobile

export function MobileMenuButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className="sm:hidden flex items-center justify-center p-1.5 -mr-1 rounded hover:bg-secondary/60 hover:text-foreground transition-colors"
      aria-label="Menu"
      aria-expanded={open}
    >
      {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
    </button>
  )
}

export function MobileSheet({ onNavigate }: { onNavigate: () => void }) {
  return (
    <nav aria-label="Main" className="sm:hidden border-b border-border bg-card shrink-0 z-40 px-2 py-2 space-y-2">
      {NAV_GROUPS.map(({ id, heading }) => (
        <div key={id}>
          <p className="px-2 pb-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground/60">{heading}</p>
          <div className="grid grid-cols-2 gap-1">
            {itemsOf(id).map((item) => {
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={onNavigate}
                  className="flex items-center gap-2 px-3 py-2 rounded text-sm text-muted-foreground hover:text-foreground hover:bg-secondary/60 transition-colors [&.active]:text-primary [&.active]:bg-primary/10 [&.active]:font-medium"
                >
                  <NavIcon to={item.to} className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              )
            })}
          </div>
        </div>
      ))}
    </nav>
  )
}
