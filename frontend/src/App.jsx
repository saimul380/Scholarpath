import { useEffect, useState } from 'react'
import {
  ArrowDown, ArrowUp, ArrowUpRight, BookOpen, Bookmark, Check, ChevronDown,
  CircleHelp, Clock3, Compass, FileText, GraduationCap, History, House,
  Menu, MessageCircle, Moon, MoreHorizontal, Plus, Search, Send, Settings,
  ShieldCheck, SlidersHorizontal, Sparkles, Sun, UserRound, Wallet, X, ExternalLink, Pencil, Trash2,
} from 'lucide-react'
import programmes from './data/programmes.json'
import './message-markdown.css'

const API_BASE = import.meta.env.VITE_API_BASE || '';

function renderInlineMarkdown(value, keyPrefix) {
  // Normalize Markdown escaping sometimes introduced by model/tool output.
  const normalized = String(value).replace(/\\([*#:.?&=/%])/g, '$1')
  const pattern = /(\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^)]+\)|https?:\/\/[^\s<>)]+)/g
  return normalized.split(pattern).filter(Boolean).map((part, index) => {
    const key = `${keyPrefix}-${index}`
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={key}>{part.slice(2, -2)}</strong>
    }
    const markdownLink = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/)
    if (markdownLink) {
      return <a key={key} href={markdownLink[2]} target="_blank" rel="noreferrer">{markdownLink[1]}</a>
    }
    if (/^https?:\/\//i.test(part)) {
      const trailing = part.match(/[.,;:!?]+$/)?.[0] || ''
      const url = trailing ? part.slice(0, -trailing.length) : part
      return <span key={key}><a href={url} target="_blank" rel="noreferrer">{url}</a>{trailing}</span>
    }
    return part
  })
}

function splitMarkdownTableRow(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map(cell => cell.replace(/\\\|/g, '|').trim())
}

function isMarkdownTableSeparator(line) {
  return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line)
}

function MessageText({ text }) {
  const lines = String(text || '').split(/\r?\n/)
  const blocks = []
  let paragraph = []
  let listItems = []
  let listType = null

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push({ type: 'p', content: paragraph.join(' ') })
      paragraph = []
    }
  }
  const flushList = () => {
    if (listItems.length) {
      blocks.push({ type: listType, items: listItems })
      listItems = []
      listType = null
    }
  }

  for (let i = 0; i < lines.length; i += 1) {
    const cleanLine = lines[i].replace(/\\([*#])/g, '$1')
    const nextLine = lines[i + 1] || ''
    if (cleanLine.includes('|') && isMarkdownTableSeparator(nextLine)) {
      flushParagraph()
      flushList()
      const headers = splitMarkdownTableRow(cleanLine)
      const rows = []
      i += 2
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(splitMarkdownTableRow(lines[i]))
        i += 1
      }
      i -= 1
      blocks.push({ type: 'table', headers, rows })
      continue
    }
    const heading = cleanLine.match(/^\s{0,3}#{1,3}\s+(.+)$/)
    const bullet = cleanLine.match(/^\s*[-*]\s+(.+)$/)
    const numbered = cleanLine.match(/^\s*\d+[.)]\s+(.+)$/)
    if (!cleanLine.trim()) {
      flushParagraph()
      flushList()
    } else if (heading) {
      flushParagraph()
      flushList()
      blocks.push({ type: 'h', content: heading[1] })
    } else if (bullet || numbered) {
      flushParagraph()
      const nextType = bullet ? 'ul' : 'ol'
      if (listType && listType !== nextType) flushList()
      listType = nextType
      listItems.push((bullet || numbered)[1])
    } else {
      flushList()
      paragraph.push(cleanLine.trim())
    }
  }
  flushParagraph()
  flushList()

  return (
    <div className="message-text">
      {blocks.map((block, index) => {
        if (block.type === 'p') return <p key={index}>{renderInlineMarkdown(block.content, `p-${index}`)}</p>
        if (block.type === 'h') return <h3 key={index}>{renderInlineMarkdown(block.content, `h-${index}`)}</h3>
        if (block.type === 'table') return (
          <div className="message-table-wrap" key={index}>
            <table className="message-table">
              <thead><tr>{block.headers.map((cell, cellIndex) => <th key={cellIndex}>{renderInlineMarkdown(cell, `th-${index}-${cellIndex}`)}</th>)}</tr></thead>
              <tbody>{block.rows.map((row, rowIndex) => <tr key={rowIndex}>{block.headers.map((_, cellIndex) => <td key={cellIndex}>{renderInlineMarkdown(row[cellIndex] || '—', `td-${index}-${rowIndex}-${cellIndex}`)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        )
        const ListTag = block.type
        return <ListTag key={index}>{block.items.map((item, itemIndex) => <li key={itemIndex}>{renderInlineMarkdown(item, `l-${index}-${itemIndex}`)}</li>)}</ListTag>
      })}
    </div>
  )
}

function getThreadId() {
  let id = localStorage.getItem('scholarpath-thread-id');
  if (!id) {
    id = globalThis.crypto?.randomUUID?.() || `thread-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    localStorage.setItem('scholarpath-thread-id', id);
  }
  return id;
}

const suggestions = [
  { icon: GraduationCap, text: 'Find MSc programmes in Germany' },
  { icon: ShieldCheck, text: 'Check my admission eligibility' },
  { icon: Wallet, text: 'Estimate my study budget' },
  { icon: Bookmark, text: 'Explore scholarships for Bangladeshis' },
]

const navItems = [
  { label: 'New chat', icon: Plus, id: 'chat', primary: true },
  { label: 'Explore programmes', icon: Compass, id: 'programmes' },
  { label: 'My shortlist', icon: Bookmark, id: 'shortlist' },
  { label: 'My profile', icon: UserRound, id: 'profile' },
]

function countryName(code) {
  return ({ IT: 'Italy', DE: 'Germany', AT: 'Austria', NO: 'Norway', DK: 'Denmark', US: 'USA', CA: 'Canada', AU: 'Australia' })[code] || code
}

function money(value, currency = 'EUR') {
  if (value === null || value === undefined) return 'Not stated'
  return new Intl.NumberFormat('en', { style: 'currency', currency, maximumFractionDigits: 0 }).format(value)
}

function ProgrammeCard({ item, saved, onSave }) {
  const tuition = item.tuition_per_year?.amount
  const periods = [...new Set((item.application_periods || []).map(p => String(p.semester || '').toLowerCase()).filter(Boolean))]
  const intakeLabel = item.intake === 'winter_and_summer'
    ? 'Winter & Summer'
    : item.intake && item.intake !== 'not_confirmed'
      ? item.intake.replace(/[-_]/g, ' ').replace(/^./, c => c.toUpperCase())
      : periods.length ? periods.map(x => x.charAt(0).toUpperCase() + x.slice(1)).join(' & ') + ' (DAAD windows)'
      : 'Not confirmed'
  const tuitionLabel = tuition === 0 ? 'No tuition' : tuition == null ? 'Not verified' : money(tuition, item.tuition_per_year?.currency)
  const primaryUrl = item.programme_url || item.sources?.[0]?.url
  const primaryLabel = item.programme_url ? 'Official university programme page' : 'Official DAAD programme listing'
  const status = item.status === 'verified' ? 'Verified' : item.status === 'previous_cycle' ? 'Previous cycle' : item.status === 'draft' ? 'Needs review' : 'Details needed'
  return (
    <article className="programme-card">
      <div className="programme-topline">
        <span className="country-pill"><span className={`flag flag-${item.country.toLowerCase()}`} />{countryName(item.country)}</span>
        <button className={`icon-button save-button ${saved ? 'is-saved' : ''}`} onClick={() => onSave(item.id)} aria-label={saved ? 'Remove from shortlist' : 'Save programme'}>
          <Bookmark size={16} fill={saved ? 'currentColor' : 'none'} />
        </button>
      </div>
      <div className="uni-name">{item.university}</div>
      <h3>{item.name}</h3>
      <div className="programme-meta"><span>{item.city}</span><span className="meta-dot" /> <span>{item.language === 'en' ? 'English' : item.language}</span></div>
      <div className="programme-facts">
        <div><span>Tuition / year</span><strong>{tuitionLabel}</strong></div>
        <div><span>Available intake</span><strong>{intakeLabel}</strong></div>
        {item.semester_contribution?.amount != null && <div><span>Semester contribution</span><strong>{money(item.semester_contribution.amount, item.semester_contribution.currency)} / semester</strong></div>}
      </div>
      <div className="programme-bottom"><span className={`status-pill ${item.status}`}>{status}</span><span className="source-count"><FileText size={13} /> {item.sources?.length || 0} sources</span></div>
      <div className="programme-links">{primaryUrl && <a href={primaryUrl} target="_blank" rel="noreferrer"><ExternalLink size={13} /> {primaryLabel}</a>}{(item.sources || []).filter(source => source.url && source.url !== primaryUrl).slice(0, 2).map((source, index) => <a key={source.url || index} href={source.url} target="_blank" rel="noreferrer"><ExternalLink size={13} /> {index === 0 ? 'Additional official source' : 'More details'}</a>)}</div>
    </article>
  )
}

function Sidebar({ active, setActive, onNewChat, theme, toggleTheme, mobileOpen, closeMobile, chats, onOpenChat, onRenameChat, onDeleteChat }) {
  return <>
    {mobileOpen && <button className="mobile-scrim" onClick={closeMobile} aria-label="Close menu" />}
    <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <div className="brand-row"><div className="brand-mark"><GraduationCap size={21} strokeWidth={2.1} /></div><span className="brand-name">Scholar<span>Path</span></span><button className="icon-button sidebar-close" onClick={closeMobile} aria-label="Close sidebar"><X size={18} /></button></div>
      <button className="new-chat-button" onClick={() => { onNewChat(); closeMobile() }}><Plus size={17} /> New chat <span>⌘ K</span></button>
      <div className="nav-label">WORKSPACE</div>
      <nav className="main-nav">{navItems.filter(x => !x.primary).map(item => { const Icon = item.icon; return <button key={item.id} className={`nav-item ${active === item.id ? 'active' : ''}`} onClick={() => { setActive(item.id); closeMobile() }}><Icon size={17} /><span>{item.label}</span></button> })}</nav>
      <div className="recent-heading"><span className="nav-label">RECENT CHATS</span><span className="recent-count">{chats.length}</span></div>
      <div className="recent-list">{chats.length ? chats.slice().sort((a,b) => b.updatedAt-a.updatedAt).map(chat => <div className={`recent-chat ${active === 'chat' && chat.active ? 'recent-active' : ''}`} key={chat.id}><button className="recent-item" onClick={() => { onOpenChat(chat.id); closeMobile() }}><MessageCircle size={15} /><span>{chat.title || 'New conversation'}</span></button><div className="recent-actions"><button className="icon-button tiny" title="Rename chat" onClick={() => onRenameChat(chat.id)}><Pencil size={13}/></button><button className="icon-button tiny" title="Delete chat" onClick={() => onDeleteChat(chat.id)}><Trash2 size={13}/></button></div></div>) : <p className="recent-empty">Your conversations will appear here.</p>}</div>
      <div className="sidebar-spacer"/><div className="sidebar-note"><div className="note-icon"><ShieldCheck size={16}/></div><div><strong>Grounded guidance</strong><p>Answers backed by official sources, not guesses.</p></div></div>
      <div className="sidebar-footer"><button className="nav-item" onClick={() => setActive('settings')}><Settings size={17}/><span>Settings</span></button><button className="theme-toggle" onClick={toggleTheme}>{theme === 'light' ? <Moon size={16}/> : <Sun size={16}/>}<span>{theme === 'light' ? 'Dark appearance' : 'Light appearance'}</span><span className="toggle-track"><i/></span></button><div className="user-row"><div className="avatar">SS</div><div className="user-copy"><strong>Student workspace</strong><span>Profile stored on this device</span></div></div></div>
    </aside>
  </>
}

function ChatView({ messages, setMessages, onNavigate, savedIds, onSave, apiStatus, setApiStatus, threadId, profile }) {
  const [input, setInput] = useState('')
  const [showSources, setShowSources] = useState(true)
  const [copied, setCopied] = useState(false)
  const [selectedQuote, setSelectedQuote] = useState('')

  const [isSending, setIsSending] = useState(false)
  const [pendingApproval, setPendingApproval] = useState(null)
  const [approvalBusy, setApprovalBusy] = useState(false)
  const [editBody, setEditBody] = useState('')

  const sendMessage = async (value = input) => {
    const clean = value.trim()
    if (!clean || isSending) return
    const contextualMessage = selectedQuote ? `Regarding this selected text: “${selectedQuote}”\n\n${clean}` : clean
    setMessages(prev => [...prev, { role: 'user', text: contextualMessage }])
    setInput('')
    setSelectedQuote('')
    setIsSending(true)
    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: contextualMessage, thread_id: threadId, profile }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `API error (${response.status})`)
      setApiStatus('connected')
      setMessages(prev => [...prev, {
        role: 'assistant',
        text: data.reply || (data.interrupt ? 'An email is waiting for your approval.' : 'The assistant returned an empty response.'),
        path: data.path || [],
      }])
      if (data.interrupt) {
        setPendingApproval(data.interrupt)
        setEditBody(data.interrupt.body || '')
      }
    } catch (error) {
      setApiStatus('disconnected')
      setMessages(prev => [...prev, {
        role: 'assistant',
        text: `I couldn't reach ScholarPath's API. ${error.message}. Check that FastAPI is running at http://127.0.0.1:8000.`,
        isError: true,
      }])
    } finally {
      setIsSending(false)
    }
  }

  const decideApproval = async (decision) => {
    setApprovalBusy(true)
    try {
      const response = await fetch(`${API_BASE}/api/approval`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          thread_id: threadId,
          decision,
          edited_body: decision === 'approve' && editBody !== (pendingApproval?.body || '') ? editBody : null,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `API error (${response.status})`)
      setMessages(prev => [...prev, { role: 'assistant', text: data.reply || `Email ${decision} action processed.` }])
      setPendingApproval(data.interrupt || null)
    } catch (error) {
      setMessages(prev => [...prev, { role: 'assistant', text: `Approval failed: ${error.message}`, isError: true }])
    } finally {
      setApprovalBusy(false)
    }
  }

  return (
    <div className="chat-layout">
      <main className="chat-main">
        <div className="chat-topbar"><div className="topbar-context"><span className="online-dot" /> <span>Study abroad advisor</span><ChevronDown size={14} /></div><div className="topbar-actions">{profile && <span className="profile-shared-label"><ShieldCheck size={12}/> Profile shared with this chat</span>}<span className={`preview-label ${apiStatus === 'connected' ? 'api-connected' : 'api-disconnected'}`}><span /> {apiStatus === 'connected' ? 'Backend connected' : apiStatus === 'checking' ? 'Connecting…' : 'Backend offline'}</span><button className="icon-button" aria-label="Conversation options"><MoreHorizontal size={19} /></button></div></div>
        <div className="conversation-scroll" onMouseUp={() => {
          const selection = window.getSelection?.()?.toString().trim()
          if (selection && selection.length > 2) setSelectedQuote(selection.slice(0, 1200))
        }}>
          <div className="conversation-inner">
            {messages.length === 0 ? (
              <div className="welcome-block">
                <div className="welcome-orb"><Sparkles size={25} /></div>
                <div className="eyebrow">YOUR NEXT CHAPTER STARTS HERE</div>
                <h1>Let’s find your<br /><em>way forward.</em></h1>
                <p className="welcome-copy">Tell me what you want to study, where you’d like to go, and what matters most. We’ll work through your options together.</p>
                <div className="suggestion-grid">
                  {suggestions.map(({ icon: Icon, text }) => <button key={text} className="suggestion-card" onClick={() => sendMessage(text)}><span className="suggestion-icon"><Icon size={17} /></span><span>{text}</span><ArrowUpRight size={15} className="suggestion-arrow" /></button>)}
                </div>
                <div className="welcome-footnote"><ShieldCheck size={14} /> Every recommendation is tied to a source. Unknown details stay unknown.</div>
              </div>
            ) : (
              <div className="message-list">
                {messages.map((m, i) => <div key={i} className={`message-row ${m.role}`}><div className={`message-avatar ${m.role}`}>{m.role === 'assistant' ? <GraduationCap size={17} /> : 'SS'}</div><div className="message-content"><div className="message-author">{m.role === 'assistant' ? 'ScholarPath' : 'You'}</div><MessageText text={m.text} />{m.role === 'assistant' && m.isError && <div className="preview-disclaimer error-note"><CircleHelp size={14} /> Connection / response error</div>}</div></div>)}
              </div>
            )}
          </div>
        </div>
        {pendingApproval && <div className="approval-card">
          <div className="approval-heading"><ShieldCheck size={17} /><strong>Email approval required</strong></div>
          <p><b>To:</b> {pendingApproval.to || 'Add the university’s verified admissions email before sending'}</p>
          <p><b>Subject:</b> {pendingApproval.subject || 'Application enquiry'}</p>
          {!pendingApproval.to && <small className="approval-recipient-note">I could not verify an official recipient address from the programme record. The draft is still ready; add the correct address from the university website when you send it.</small>}
          <textarea value={editBody} onChange={e => setEditBody(e.target.value)} aria-label="Email draft" />
          <div className="approval-actions">
            <button className="secondary-button" disabled={approvalBusy} onClick={() => decideApproval('reject')}>Reject</button>
            <button className="primary-button" disabled={approvalBusy} onClick={() => decideApproval('approve')}>{approvalBusy ? 'Processing…' : 'Approve draft'}</button>
          </div>
          <small>Approving follows the existing project workflow; it does not send an email directly.</small>
        </div>}
        {isSending && <div className="typing-indicator"><span /> ScholarPath is thinking…</div>}
        <div className="composer-area">
          {selectedQuote && <div className="quote-context"><div><strong>Replying to selected text</strong><span>{selectedQuote}</span></div><button type="button" onClick={() => setSelectedQuote('')} aria-label="Remove quoted text"><X size={16}/></button></div>}
          <div className="composer"><textarea value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() } }} placeholder="Ask about programmes, eligibility, costs or scholarships..." rows={1} /><div className="composer-bottom"><div className="composer-hints"><span><span className="hint-dot" /> Source-backed answers</span><span className="hint-separator">·</span><span>Shift + Enter for new line</span></div><button className="send-button" onClick={() => sendMessage()} disabled={!input.trim() || isSending} aria-label="Send message"><ArrowUp size={18} /></button></div></div><p className="composer-disclaimer">ScholarPath can make mistakes. Always verify deadlines and requirements with the official university.</p></div>
      </main>

    </div>
  )
}

function ProgrammesView({ savedIds, onSave }) {
  const [query, setQuery] = useState('')
  const [country, setCountry] = useState('all')
  const countries = [...new Set(programmes.map(p => p.country).filter(Boolean))].sort()
  const filtered = programmes.filter(p => `${p.university} ${p.name} ${p.city}`.toLowerCase().includes(query.toLowerCase()) && (country === 'all' || p.country === country))
  return <section className="page-view"><div className="page-heading"><div><div className="eyebrow">DISCOVER YOUR OPTIONS</div><h1>Explore programmes</h1><p>Browse the programme records currently available in ScholarPath.</p></div><span className="record-count">{filtered.length} of {programmes.length} records</span></div><div className="filter-row"><div className="search-field"><Search size={17} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search university or programme" /></div><select value={country} onChange={e => setCountry(e.target.value)}><option value="all">All countries</option>{countries.map(code => <option key={code} value={code}>{countryName(code)}</option>)}</select></div><div className="programme-grid">{filtered.map(item => <ProgrammeCard key={item.id} item={item} saved={savedIds.includes(item.id)} onSave={onSave} />)}</div><div className="dataset-note"><ShieldCheck size={16} /><span>This is the current local dataset, not a live university catalogue. Some records refer to previous admission cycles or need review.</span></div></section>
}

function ShortlistView({ savedIds, onSave }) {
  const saved = programmes.filter(p => savedIds.includes(p.id))
  return <section className="page-view"><div className="page-heading"><div><div className="eyebrow">YOUR SAVED OPTIONS</div><h1>My shortlist</h1><p>Keep the programmes you want to compare in one place.</p></div><span className="record-count">{saved.length} saved</span></div>{saved.length ? <div className="programme-grid">{saved.map(item => <ProgrammeCard key={item.id} item={item} saved onSave={onSave} />)}</div> : <div className="empty-state"><div className="empty-icon"><Bookmark size={24} /></div><h2>Your shortlist is waiting</h2><p>Save a programme from Explore programmes and it’ll appear here.</p></div>}</section>
}

function ProfileView({ profile, onSaveProfile, onSendProfile }) {
  const [form, setForm] = useState(profile)
  useEffect(() => setForm(profile), [profile])
  const update = (key, value) => setForm(prev => ({ ...prev, [key]: value }))
  return <section className="page-view"><div className="page-heading"><div><div className="eyebrow">YOUR ACADEMIC DETAILS</div><h1>My profile</h1><p>Add your real academic details once. ScholarPath can use them when you ask for tailored recommendations.</p></div><span className="record-count">Saved on this device</span></div>
    <div className="profile-form-card"><div className="form-card-title"><div className="form-icon"><UserRound size={18}/></div><div><h2>Academic profile</h2><p>Your profile stays private in this browser unless you explicitly send it to a chat.</p></div></div>
      <div className="form-grid">
        <label>Preferred name<input value={form.name || ''} onChange={e=>update('name',e.target.value)} placeholder="e.g. Saimul"/></label>
        <label>Degree<input value={form.degree || ''} onChange={e=>update('degree',e.target.value)} placeholder="e.g. BSc"/></label>
        <label>Field of study<input value={form.field_of_study || ''} onChange={e=>update('field_of_study',e.target.value)} placeholder="e.g. Computer Science & Engineering"/></label>
        <label>CGPA<input value={form.cgpa || ''} onChange={e=>update('cgpa',e.target.value)} placeholder="e.g. 3.77"/></label>
        <label>CGPA scale<select value={form.cgpa_scale || '4.0'} onChange={e=>update('cgpa_scale',e.target.value)}><option value="4.0">4.0</option><option value="5.0">5.0</option><option value="10.0">10.0</option></select></label>
        <label>Nationality<input value={form.nationality || ''} onChange={e=>update('nationality',e.target.value)} placeholder="e.g. Bangladeshi"/></label>
        <label>English test<select value={form.english_test || ''} onChange={e=>update('english_test',e.target.value)}><option value="">Not added</option><option>IELTS Academic</option><option>IELTS General</option><option>TOEFL iBT</option><option>Duolingo English Test</option></select></label>
        <label>English score<input value={form.english_score || ''} onChange={e=>update('english_score',e.target.value)} placeholder="e.g. 7.0"/></label>
        <label>Preferred countries<input value={form.preferred_countries || ''} onChange={e=>update('preferred_countries',e.target.value)} placeholder="e.g. Germany, Italy"/></label>
        <label>Annual budget (EUR)<input value={form.annual_budget || ''} onChange={e=>update('annual_budget',e.target.value)} placeholder="Optional"/></label>
      </div><div className="form-footer"><span><ShieldCheck size={14}/> Saved locally. It will not be shared with chat unless you choose to send it.</span><div className="profile-actions"><button className="secondary-button" onClick={()=>onSaveProfile(form)}>Save profile</button><button className="primary-button" onClick={()=>onSendProfile(form)}>Send profile to chat <ArrowUpRight size={13}/></button></div></div>
    </div></section>
}

function SettingsView({ theme, toggleTheme }) {
  return <section className="page-view"><div className="page-heading"><div><div className="eyebrow">MAKE IT YOURS</div><h1>Settings</h1><p>Adjust how ScholarPath looks and feels.</p></div></div><div className="settings-card"><div className="settings-row"><div className="settings-icon">{theme === 'light' ? <Sun size={18} /> : <Moon size={18} />}</div><div><strong>Appearance</strong><span>Choose a light or dark workspace.</span></div><button className="secondary-button" onClick={toggleTheme}>Switch to {theme === 'light' ? 'dark' : 'light'}</button></div><div className="settings-row"><div className="settings-icon"><ShieldCheck size={18} /></div><div><strong>Source transparency</strong><span>Programme records show their source and verification status.</span></div><span className="enabled-label"><Check size={13} /> On</span></div></div></section>
}

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('scholarpath-theme') || 'light')
  const [active, setActive] = useState('chat')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [profile, setProfile] = useState(() => { try { return JSON.parse(localStorage.getItem('scholarpath-profile') || '{}') } catch { return {} } })
  const [profileShared, setProfileShared] = useState(() => { try { const id=localStorage.getItem('scholarpath-thread-id'); const all=JSON.parse(localStorage.getItem('scholarpath-chats') || '[]'); return Boolean(all.find(c=>c.id===id)?.profileShared) } catch { return false } })
  const [savedIds, setSavedIds] = useState(() => { try { return JSON.parse(localStorage.getItem('scholarpath-saved') || '[\"DE-TUM-01\",\"IT-PI-01\"]') } catch { return [] } })
  const [chats, setChats] = useState(() => { try { return JSON.parse(localStorage.getItem('scholarpath-chats') || '[]') } catch { return [] } })
  const [threadId, setThreadId] = useState(() => { let id=localStorage.getItem('scholarpath-thread-id'); if(!id){id=globalThis.crypto?.randomUUID?.() || `thread-${Date.now()}-${Math.random().toString(16).slice(2)}`; localStorage.setItem('scholarpath-thread-id',id)} return id })
  const [messages, setMessages] = useState(() => { try { const id=localStorage.getItem('scholarpath-thread-id'); const all=JSON.parse(localStorage.getItem('scholarpath-chats') || '[]'); return all.find(c=>c.id===id)?.messages || [] } catch { return [] } })
  const [apiStatus, setApiStatus] = useState('checking')
  useEffect(() => { fetch(`${API_BASE}/api/health`).then(r=>{if(!r.ok) throw new Error('API unavailable'); return r.json()}).then(()=>setApiStatus('connected')).catch(()=>setApiStatus('disconnected')) }, [])
  useEffect(() => localStorage.setItem('scholarpath-chats', JSON.stringify(chats)), [chats])
  useEffect(() => localStorage.setItem('scholarpath-profile', JSON.stringify(profile)), [profile])
  useEffect(() => localStorage.setItem('scholarpath-saved', JSON.stringify(savedIds)), [savedIds])
  useEffect(() => { if (!threadId) return; setChats(prev => { const found=prev.some(c=>c.id===threadId); const title=messages.find(m=>m.role==='user')?.text?.slice(0,42) || 'New conversation'; const updated=prev.map(c=>c.id===threadId?{...c,messages,profileShared,updatedAt:Date.now(),title:c.title==='New conversation'?title:c.title}:c); return found?updated:[{id:threadId,title,messages,profileShared,updatedAt:Date.now()},...prev] }) }, [messages, threadId, profileShared])
  const toggleTheme = () => setTheme(prev=>{const next=prev==='light'?'dark':'light';localStorage.setItem('scholarpath-theme',next);return next})
  const onSave = id => setSavedIds(prev=>prev.includes(id)?prev.filter(x=>x!==id):[...prev,id])
  const onSaveProfile = data => { setProfile(data) }
  const onSendProfile = data => { setProfile(data); setProfileShared(true); setActive('chat') }
  const onNewChat = () => { const id=globalThis.crypto?.randomUUID?.() || `thread-${Date.now()}-${Math.random().toString(16).slice(2)}`; localStorage.setItem('scholarpath-thread-id',id); setThreadId(id); setMessages([]); setProfileShared(false); setActive('chat') }
  const onOpenChat = id => { const item=chats.find(c=>c.id===id); if(!item)return; setThreadId(id); localStorage.setItem('scholarpath-thread-id',id); setMessages(item.messages||[]); setProfileShared(Boolean(item.profileShared)); setActive('chat') }
  const onRenameChat = id => { const item=chats.find(c=>c.id===id); const name=window.prompt('Rename conversation',item?.title||''); if(name?.trim()) setChats(prev=>prev.map(c=>c.id===id?{...c,title:name.trim()}:c)) }
  const onDeleteChat = id => { if(!window.confirm('Delete this conversation from this browser?')) return; setChats(prev=>prev.filter(c=>c.id!==id)); if(threadId===id) onNewChat() }
  const currentTitle = ({chat:'New conversation',programmes:'Explore programmes',shortlist:'My shortlist',profile:'My profile',settings:'Settings'})[active]
  const hasProfile = Object.values(profile).some(value => String(value || '').trim())
  return <div className={`app-shell theme-${theme}`}>
    <Sidebar active={active} setActive={setActive} onNewChat={onNewChat} theme={theme} toggleTheme={toggleTheme} mobileOpen={mobileOpen} closeMobile={()=>setMobileOpen(false)} chats={chats.map(c=>({...c,active:c.id===threadId}))} onOpenChat={onOpenChat} onRenameChat={onRenameChat} onDeleteChat={onDeleteChat}/>
    <div className="main-shell"><header className="mobile-topbar"><button className="icon-button" onClick={()=>setMobileOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div className="mobile-brand"><GraduationCap size={19}/> ScholarPath</div><button className="icon-button" onClick={toggleTheme} aria-label="Toggle theme">{theme==='light'?<Moon size={18}/>:<Sun size={18}/>}</button></header>
      {active==='chat' && <ChatView messages={messages} setMessages={setMessages} onNavigate={setActive} savedIds={savedIds} onSave={onSave} apiStatus={apiStatus} setApiStatus={setApiStatus} threadId={threadId || 'new-chat'} profile={profileShared && hasProfile ? profile : null}/>}
      {active==='programmes' && <ProgrammesView savedIds={savedIds} onSave={onSave}/>}
      {active==='shortlist' && <ShortlistView savedIds={savedIds} onSave={onSave}/>}
      {active==='profile' && <ProfileView profile={profile} onSaveProfile={onSaveProfile} onSendProfile={onSendProfile}/>}
      {active==='settings' && <SettingsView theme={theme} toggleTheme={toggleTheme}/>}
      <div className="mobile-page-title">{currentTitle}</div>
    </div>
  </div>
}
