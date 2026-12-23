import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'

const API = (
  import.meta.env.VITE_API_URL ||
  'https://twiggy-genie-production-1e8864ab.up.railway.app'
).replace(/\/+$/, '')
let token = sessionStorage.getItem('t') ?? ''
const headers = () => ({ 'Content-Type': 'application/json', Authorization: `Bearer ${token}` })
class ApiError extends Error { constructor(message: string, readonly status: number) { super(message) } }
function clearLocalAuth(reason = 'expired') {
  token = ''
  sessionStorage.removeItem('t')
  window.dispatchEvent(new CustomEvent('twiggy-auth-cleared',{detail:reason}))
}
async function api(path: string, method = 'GET', body?: unknown) {
  let r: Response
  try { r = await fetch(API + path, { method, headers: headers(), body: body ? JSON.stringify(body) : undefined }) }
  catch { throw new Error(`Could not reach the Twiggy Genie backend at ${API}. Check that the backend is running and VITE_API_URL is correct.`) }
  if (r.status === 401 && token) clearLocalAuth()
  const raw = await r.text()
  let data: any = {}
  try { data = raw ? JSON.parse(raw) : {} } catch { data = { detail: raw } }
  if (!r.ok) throw new ApiError(typeof data?.detail === 'string' ? data.detail : 'Request failed: check your input', r.status)
  return data
}
const form = (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault()
  const f: any = Object.fromEntries(new FormData(e.currentTarget))
  if ('budget' in f) { f.budget = Number(f.budget); f.allergens = f.allergens.split(',').filter((a: string) => a.trim()) }
  return f
}
const ProfileFields = ({ p = {} as any }) => <>
  <label>Your name<input name="name" autoComplete="name" maxLength={100} placeholder="Name shown on your account" defaultValue={p.name} /></label>
  <label>Dietary preference<select name="diet" aria-label="Dietary preference" defaultValue={p.diet}>{['veg', 'nonveg', 'jain', 'eggetarian'].map(x => <option key={x}>{x}</option>)}</select></label>
  <label>Delivery city<select name="city" aria-label="Delivery city" defaultValue={p.city}>{['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'].map(x => <option key={x}>{x}</option>)}</select></label>
  <label>Allergies<input name="allergens" placeholder="Comma separated" defaultValue={p.allergens?.join(',')} /></label>
  <label>Order budget<input name="budget" type="number" min="1" required placeholder="Budget ₹" defaultValue={p.budget} /></label>
  <label>Delivery address<input id="delivery-address" name="address" autoComplete="street-address" placeholder="Delivery address" defaultValue={p.address} /></label>
</>

const gid = new URLSearchParams(location.search).get('group')
const art = (name: string) => [
  ['egg fried rice', '🍳'], ['lemon rice', '🍋'], ['schezwan fried rice', '🌶️'], ['jeera rice', '🍚'],
  ['biryani', '🍛'], ['pulao|fried rice|rice bowl', '🍚'], ['dosa|uttapam', '🥞'], ['idli', '🥟'],
  ['pizza', '🍕'], ['burger|vada pav', '🍔'], ['sandwich|toast|club', '🥪'], ['roll|wrap|shawarma', '🌯'],
  ['noodle|manchurian|ramen', '🍜'], ['pasta|spaghetti|macaroni', '🍝'], ['roti|naan|paratha|chapati', '🫓'],
  ['kulfi|ice cream', '🍦'], ['cake|pastry|cupcake', '🍰'], ['jamun|halwa|pudding', '🍮'], ['sweet|dessert', '🍨'],
  ['lassi|milkshake|shake', '🥛'], ['chai|tea', '🫖'], ['coffee|espresso', '☕'], ['juice|smoothie', '🧃'],
  ['fish|prawn|shrimp|seafood', '🍤'], ['chicken|mutton|kebab|tandoori', '🍗'], ['egg|omelette', '🍳'],
  ['salad|greens', '🥗'], ['soup|dal|curry', '🍲'], ['thali|meal combo|bento', '🍱'], ['samosa|momo|dumpling', '🥟'],
  ['poha|upma', '🥣'], ['taco|nacho', '🌮'], ['donut|doughnut', '🍩'], ['bread|bagel', '🥯'],
].find(([k]) => new RegExp(k, 'i').test(name))?.[1] ?? '🍽️'
const photo = (name: string) => {
  const key = name.toLowerCase()
  const id = /pizza/.test(key) ? 'photo-1513104890138-7c749659a591' : /burger|vada pav/.test(key) ? 'photo-1568901346375-23c9450c58cd' : /biryani|rice|pulao|chicken|mutton/.test(key) ? 'photo-1563379091339-03246963d7d4' : /dosa|idli|uttapam/.test(key) ? 'photo-1589301760014-d929f3979dbc' : /noodle|manchurian|ramen/.test(key) ? 'photo-1569718212165-3a8278d5f624' : /ice|kulfi|jamun|halwa|cake|dessert/.test(key) ? 'photo-1488477181946-6428a0291777' : /salad|greens|healthy/.test(key) ? 'photo-1512621776951-a57141f2eefd' : 'photo-1547592180-85f173990554'
  return `https://images.unsplash.com/${id}?auto=format&fit=crop&w=420&q=78`
}
const Thumb = ({ name }: { name: string }) => <span aria-hidden="true" className="food-thumb"><span className="food-icon-badge">{art(name)}</span><img src={photo(name)} alt="" loading="lazy" onError={e => { e.currentTarget.style.display = 'none' }} /></span>
const Bill = ({ c }: { c: any }) => <dl className="bill"><dt>Subtotal</dt><dd>₹{c.subtotal}</dd><dt>Delivery</dt><dd>{c.delivery_fee ? `₹${c.delivery_fee}` : 'Free'}</dd><dt className="font-bold">Total</dt><dd className="font-bold">₹{c.total}</dd></dl>

function App() {
  const [authed, setAuthed] = useState(!!token), [signup, setSignup] = useState(false)
  const resetToken = new URLSearchParams(location.search).get('reset')
  const [authPage, setAuthPage] = useState<'login' | 'forgot' | 'reset'>(resetToken ? 'reset' : 'login')
  const [authMessage, setAuthMessage] = useState('')
  const [resetRequested, setResetRequested] = useState(false)
  useEffect(() => {
    const onAuthCleared = (event:Event) => {
      const reason=(event as CustomEvent<string>).detail
      setAuthed(false); setAuthPage('login'); setSignup(false); setData(null); setMenu([])
      setCart({ items: [], subtotal: 0, delivery_fee: 0, total: 0 }); setGroupData(null); setPreview(null)
      setAccountProfile(null);setLog([]); setText(''); setDone(''); setError(''); setAuthMessage(reason==='logout'?'You are logged out.':'Your session expired. Please log in again.')
    }
    window.addEventListener('twiggy-auth-cleared', onAuthCleared)
    return () => window.removeEventListener('twiggy-auth-cleared', onAuthCleared)
  }, [])
  const [tab, setTab] = useState(gid ? 'Group' : 'Home'), [data, setData] = useState<any>(null), [menu, setMenu] = useState<any[]>([])
  const [groupData,setGroupData]=useState<any>(null)
  const [featured, setFeatured] = useState<any[]>([]), [recentOrders, setRecentOrders] = useState<any[]>([]), [selectedRestaurant, setSelectedRestaurant] = useState<any>(null)
  const [cart, setCart] = useState<any>({ items: [], total: 0 }), [preview, setPreview] = useState<any>(null)
  const [log, setLog] = useState<string[]>([]), [text, setText] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [query, setQuery] = useState(''), [rating, setRating] = useState(0), [sort, setSort] = useState('rating')
  const [cuisineFilter, setCuisineFilter] = useState(''), [maxPrice, setMaxPrice] = useState(''), [maxEta, setMaxEta] = useState('')
  const [high, setHigh] = useState(false), [placing, setPlacing] = useState(false), [done, setDone] = useState('')
  const [copyStatus, setCopyStatus] = useState('Copy invite link'), [openOrderId, setOpenOrderId] = useState<number | null>(null), [showPassword,setShowPassword]=useState(false)
  const [profileMenu,setProfileMenu]=useState(false)
  const [profileSaved,setProfileSaved]=useState(false)
  const [accountProfile,setAccountProfile]=useState<any>(null), [accountTarget,setAccountTarget]=useState<string|null>(null)
  const profileMenuRef=useRef<HTMLDivElement>(null)
  useEffect(()=>{
    if(!profileMenu)return
    const outside=(event:PointerEvent)=>{if(!profileMenuRef.current?.contains(event.target as Node))setProfileMenu(false)}
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape')setProfileMenu(false)}
    document.addEventListener('pointerdown',outside);document.addEventListener('keydown',escape)
    return()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape)}
  },[profileMenu])
  useEffect(()=>{if(authed)run(async()=>setAccountProfile(await api('/api/profile')))},[authed])
  useEffect(()=>{
    if(tab!=='Profile'||data?.tab!=='Profile'||!accountTarget)return
    const target=accountTarget
    requestAnimationFrame(()=>document.getElementById(target)?.scrollIntoView({behavior:'smooth',block:'center'}))
    setAccountTarget(null)
  },[tab,data,accountTarget])
  useEffect(() => setHigh(false), [preview])
  const qty = (id: string, group = false) => group ? groupData?.items?.filter((i:any)=>i.mine&&i.dish_id===id).reduce((n:number,i:any)=>n+i.quantity,0)??0 : cart.items.find((i: any) => i.dish_id === id)?.quantity ?? 0
  const Stepper = ({ id, group = false }: { id: string; group?: boolean }) => <span className="quantity-stepper"><button className="ghost" aria-label="Decrease quantity" onClick={() => setQty(id, qty(id,group) - 1,group)}>−</button><b>{qty(id,group)}</b><button className="ghost" aria-label="Increase quantity" disabled={qty(id,group) >= 20} onClick={() => setQty(id, qty(id,group) + 1,group)}>+</button></span>
  const run = (fn: () => Promise<unknown>) => { setError(''); fn().catch(e => { if (!(e instanceof ApiError && e.status === 401)) setError(e.message) }) }
  const refresh = async () => setCart(await api('/api/cart'))
  const paths: Record<string, string> = { Restaurants: '/api/restaurants', Orders: '/api/orders', Profile: '/api/profile', Home: '/api/recommendations', 'For you': '/api/recommendations', Usuals: '/api/preferences', ...(gid ? { Group: `/api/groups/${gid}` } : {}) }
  const load = async () => {
    setData(null)
    if (tab === 'Home') {
      const [recommendations, restaurants, orders] = await Promise.all([api('/api/recommendations'), api('/api/restaurants'), api('/api/orders')])
      setData({ tab, v: recommendations }); setFeatured(restaurants.slice(0, 4)); setRecentOrders(orders.slice(0, 2)); return
    }
    const path = paths[tab]
    if (path) {const value=await api(path);setData({ tab, v: value });if(tab==='Group')setGroupData(value);if(tab==='Profile')setAccountProfile(value)}
  }
  const applyRestaurantFilters = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    run(async () => {
      const params = new URLSearchParams()
      if (cuisineFilter) params.set('cuisine', cuisineFilter)
      if (rating) params.set('min_rating', String(rating))
      if (maxPrice) params.set('max_price', maxPrice)
      if (maxEta) params.set('max_eta', maxEta)
      const restaurants = await api('/api/restaurants' + (params.size ? `?${params}` : ''))
      setData({ tab: 'Restaurants', v: restaurants })
    })
  }
  useEffect(() => { if (authed) run(async () => { await refresh(); await load() }) }, [authed, tab])
  const active: string = tab === 'Orders' && data?.tab === tab ? data.v.filter((o: any) => !['DELIVERED', 'CANCELLED'].includes(o.status)).map((o: any) => o.order_id).join() : ''
  useEffect(() => {
    const stop = new AbortController()
    active.split(',').filter(Boolean).forEach(async id => {
      try {
        const r = await fetch(`${API}/api/orders/${id}/events`, { headers: headers(), signal: stop.signal })
        if (r.status === 401) { if (token) clearLocalAuth(); return }
        if (!r.ok || !r.body) throw new Error('Order tracking is unavailable')
        const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader()
        let buffer = ''
        for (let c = await reader.read(); !c.done; c = await reader.read()) {
          const parts = (buffer += c.value).split('\n\n')
          buffer = parts.pop()!
          for (const line of parts.filter(Boolean)) {
            if (!line.startsWith('data: ')) continue
            const s = JSON.parse(line.slice(6))
            setData((d: any) => d?.tab === 'Orders' ? { ...d, v: d.v.map((o: any) => o.order_id === s.order_id ? { ...o, status: s.status } : o) } : d)
            setLog(l => l.includes(`Order #${s.order_id}: ${s.status}`) ? l : [...l, `Order #${s.order_id}: ${s.status}`])
          }
        }
      } catch (e: any) { if (e.name !== 'AbortError') setError('Live tracking disconnected') }
    })
    return () => stop.abort()
  }, [active])
  const setQty = (dish_id: string, quantity: number, groupMode = !!gid) => run(async () => {
    setPreview(null)
    if (gid && groupMode) {
      const group = await api(`/api/groups/${gid}/items`, 'PUT', { dish_id, quantity });setGroupData(group);setData((d:any) => d?.tab === 'Group' ? { tab: 'Group', v: group } : d)
    } else setCart(await api('/api/cart', 'PUT', { dish_id, quantity }))
  })
  const say = (s: string) => { if ('speechSynthesis' in window) window.speechSynthesis.speak(new SpeechSynthesisUtterance(s)) }
  const listen = () => {
    const R = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition
    if (!R) return setError('Voice input is not supported in this browser. Please type.')
    const r = new R(); r.lang = 'en-IN'; r.onresult = (e: any) => setText(e.results[0][0].transcript)
    r.onerror = (e: any) => setError('Voice error: ' + e.error); r.start()
  }
  const send = () => run(async () => {
    setBusy(true); setPreview(null); setText(''); setLog(l => [...l, 'You: ' + text])
    try {
      const r = await fetch(API + '/api/chat', { method: 'POST', headers: headers(), body: JSON.stringify({ message: text }) })
      if (!r.ok) throw new Error('Chat failed')
      const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader()
      let buffer = ''
      for (let c = await reader.read(); !c.done; c = await reader.read()) {
        const parts = (buffer += c.value).split('\n\n'); buffer = parts.pop()!
        for (const part of parts) {
          const e = JSON.parse(part.slice(6))
          if (e.type === 'preview') setPreview(e.preview)
          else if (e.type === 'error') setError('Genie is unavailable right now. Please try again.')
          else setLog(l => [...l, e.type === 'tool' ? `🔧 ${e.name} ${JSON.stringify(e.args)}` : 'Genie: ' + e.text])
          if (e.type === 'text') say(e.text)
          if (e.type === 'tool') await refresh()
        }
      }
      await refresh()
    } finally { setBusy(false) }
  })
  const place = () => run(async () => {
    setPlacing(true)
    try {
      const o = await api('/api/orders', 'POST', { confirmation_id: preview.confirmation_id, confirm_high_value: preview.total > 2000 && high })
      setPreview(null); setDone(`Order #${o.order_id} placed: ₹${o.total}`); await refresh(); setMenu([]); setTab('Orders')
    } finally { setPlacing(false) }
  })
  const reorder = (order:any) => run(async()=>{
    let next=cart
    for(const item of order.items) next=await api('/api/cart','PUT',{dish_id:item.dish_id,quantity:item.quantity})
    setCart(next);setTab('Restaurants');setMenu([]);setSelectedRestaurant(null)
    window.setTimeout(()=>document.getElementById('cart')?.scrollIntoView({behavior:'smooth',block:'start'}),50)
  })
  const enter = (e: FormEvent<HTMLFormElement>) => { const f = form(e); run(async () => {
    const result = await api(signup ? '/api/register' : '/api/login', 'POST', f)
    if (typeof result.token !== 'string' || !result.token) throw new Error('The server returned an invalid login token.')
    token = result.token; sessionStorage.setItem('t', token); setAuthMessage(''); setAuthed(true)
  }) }
  const accountName=String(accountProfile?.name??'').trim()||accountProfile?.email||'Your account'
  const initials=String(accountProfile?.name??accountProfile?.email??'TG').trim().replace(/@.*$/,'').split(/[\s._-]+/).filter(Boolean).slice(0,2).map((part:string)=>part[0]).join('').toUpperCase()||'TG'
  const goAccount=(target:string)=>{setAccountTarget(target);setTab('Profile');setProfileMenu(false)}
  const logout=async()=>{
    if(!token){clearLocalAuth('logout');return}
    let logoutError=''
    try{await api('/api/logout','POST')}
    catch(e){if(!(e instanceof ApiError&&e.status===401))logoutError=e instanceof Error?e.message:'The backend could not revoke this session.'}
    clearLocalAuth('logout')
    if(logoutError)setAuthMessage('You are logged out on this device, but the server could not confirm revocation. Reconnect to the backend; the session will expire automatically.')
  }
  if (!authed && authPage === 'forgot') return <div className="auth-shell"><div className="auth-story"><span className="eyebrow">ACCOUNT RECOVERY</span><h1>Back to<br/>the good <em>stuff.</em></h1><p>We’ll help you get back to your favorite neighborhood flavors.</p><span className="auth-food">🍜　🍕　🥟　🥗</span></div><form className="max-w-sm mx-auto p-6 grid gap-2" onSubmit={e => { e.preventDefault(); const email = new FormData(e.currentTarget).get('email'); run(async () => { const result = await api('/api/password/forgot', 'POST', { email }); setAuthMessage(result.message); setResetRequested(true); setError('') }) }}>
    <span className="eyebrow">PASSWORD RESET</span><h1>Forgot password?</h1><p className="text-muted">Enter the email address linked to your account.</p><label htmlFor="reset-email">Email address</label><input id="reset-email" name="email" type="email" autoComplete="email" required maxLength={254} placeholder="you@example.com" />
    {authMessage && <p role="status" className="auth-success">{authMessage}</p>}{error && <p role="alert" className="text-red-600">{error}</p>}<button>{resetRequested ? 'Resend reset link' : 'Send reset link'}</button><button type="button" className="ghost" onClick={() => { setAuthPage('login'); setError(''); setAuthMessage('') }}>← Back to login</button>
  </form></div>
  if (!authed && authPage === 'reset') return <div className="auth-shell"><div className="auth-story"><span className="eyebrow">ACCOUNT RECOVERY</span><h1>A fresh<br/>start tastes <em>good.</em></h1><p>Choose a new password for your Twiggy Genie account.</p><span className="auth-food">🍜　🍕　🥟　🥗</span></div><form className="max-w-sm mx-auto p-6 grid gap-2" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); const password = String(f.get('password') ?? ''); const confirm = String(f.get('confirm') ?? ''); if (password !== confirm) return setError('Passwords do not match.'); run(async () => { const result = await api('/api/password/reset', 'POST', { token: resetToken, password }); setAuthMessage(result.message); setError(''); setAuthPage('login'); history.replaceState(null, '', location.pathname) }) }}>
    <span className="eyebrow">SET NEW PASSWORD</span><h1>Choose a new password</h1><p className="text-muted">Use at least 8 characters.</p><label htmlFor="new-password">New password</label><input id="new-password" name="password" type="password" minLength={8} maxLength={128} autoComplete="new-password" required /><label htmlFor="confirm-password">Confirm new password</label><input id="confirm-password" name="confirm" type="password" minLength={8} maxLength={128} autoComplete="new-password" required />
    {authMessage && <p role="status" className="auth-success">{authMessage}</p>}{error && <p role="alert" className="text-red-600">{error}</p>}<button>Update password</button><button type="button" className="ghost" onClick={() => { setAuthPage('login'); history.replaceState(null, '', location.pathname); setError('') }}>Return to login</button>
  </form></div>
  if (!authed) return <div className="auth-shell"><div className="auth-story"><span className="eyebrow">GOOD FOOD, GOOD MOOD</span><h1>Make room<br/>for <em>something</em><br/>delicious.</h1><p>Your neighborhood favorites, ready when you are.</p><span className="auth-food">🍜　🍕　🥟　🥗</span></div><form onSubmit={enter} className="max-w-sm mx-auto p-6 grid gap-2">
    <span className="eyebrow">WELCOME TO</span><h1 className="text-3xl font-bold">Twiggy Genie</h1><p className="text-muted">{signup ? 'Create your account to get started.' : 'Sign in and find your next favorite.'}</p>
    <input name="email" type="email" required placeholder="Email" />
    <div className="password-input"><input name="password" type={showPassword?'text':'password'} minLength={8} required placeholder="Password" autoComplete={signup?'new-password':'current-password'} /><button type="button" className="password-toggle" aria-label={showPassword?'Hide password':'Show password'} title={showPassword?'Hide password':'Show password'} onClick={()=>setShowPassword(v=>!v)}><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{showPassword?<><path d="M3 3l18 18"/><path d="M10.6 10.6a2 2 0 002.8 2.8"/><path d="M9.9 5.2A10.8 10.8 0 0112 5c5 0 8.5 4.4 9.5 6-.4.7-1.3 1.9-2.8 3"/><path d="M6.2 6.2C4.2 7.4 2.9 9.3 2.5 11c.7 1.3 4 6 9.5 6 1 0 1.9-.2 2.7-.5"/></>:<><path d="M2.5 12s3.2-6 9.5-6 9.5 6 9.5 6-3.2 6-9.5 6-9.5-6-9.5-6z"/><circle cx="12" cy="12" r="2.5"/></>}</svg></button></div>
    {!signup && <button type="button" className="forgot-link" onClick={() => { setAuthPage('forgot'); setError(''); setAuthMessage(''); setResetRequested(false) }}>Forgot Password?</button>}
    {signup && <ProfileFields />}
    <button>{signup ? 'Sign up' : 'Log in'}</button>
    <a className="underline cursor-pointer" onClick={() => setSignup(!signup)}>{signup ? 'Have an account?' : 'Create an account'}</a>
    {authMessage && <p role="status" className={authMessage.toLowerCase().includes('expired')||authMessage.toLowerCase().includes('could not confirm')?'auth-notice':'auth-success'}>{authMessage}</p>}<p role="alert" className="text-red-600">{error}</p>
  </form></div>
  const card = 'card flex items-center justify-between gap-3'
  const view = data?.tab === tab ? data.v : null
  return <div className="app-shell max-w-6xl mx-auto p-4 grid gap-5 md:grid-cols-[1fr_20rem]">
    <nav className="md:col-span-2 sticky top-0 z-10 bg-cream/95 py-2 flex gap-1 overflow-x-auto whitespace-nowrap items-center">
      <b className="text-brand text-xl mr-2 brand-mark"><span className="brand-icon">✳</span> twiggy<span>genie</span></b>
      {['Home', 'Genie', 'Restaurants', 'For you', 'Usuals', 'Group', 'Orders', 'Profile'].map(t => <button key={t} aria-current={tab === t} className={tab === t ? '' : 'ghost'} onClick={() => { setTab(t); setMenu([]); setError('');setProfileMenu(false) }}>{t}</button>)}
      <a href="#cart" className="cart-nav">🛍 <span>Cart</span><b>{cart.items.reduce((n: number, i: any) => n + i.quantity, 0)}</b></a>
      <div className="profile-nav" ref={profileMenuRef}><button type="button" className="account-trigger" aria-label={`Account menu for ${accountName}`} aria-haspopup="menu" aria-expanded={profileMenu} onClick={()=>setProfileMenu(v=>!v)}><span className="profile-avatar">{initials}</span><span className="account-trigger-name">{accountName}</span><svg className="account-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/></svg></button>
        <div className={`profile-menu ${profileMenu?'is-open':''}`} role="menu" aria-hidden={!profileMenu}>
          <div className="profile-menu-heading"><span className="profile-avatar">{initials}</span><div><b>{accountName}</b>{accountProfile?.email&&accountProfile.name?.trim()&&<small>{accountProfile.email}</small>}</div></div>
          <button role="menuitem" onClick={()=>goAccount('account-overview')}><span className="account-menu-icon">◉</span><span><b>My Profile</b><small>View your account details</small></span><i>→</i></button>
          <button role="menuitem" onClick={()=>goAccount('food-preferences')}><span className="account-menu-icon">✦</span><span><b>Food Preferences</b><small>Diet, allergies and budget</small></span><i>→</i></button>
          {accountProfile&&'address' in accountProfile&&<button role="menuitem" onClick={()=>goAccount('delivery-address')}><span className="account-menu-icon">⌖</span><span><b>Delivery Address</b><small>{accountProfile.address||'Add a delivery address'}</small></span><i>→</i></button>}
          <button role="menuitem" onClick={()=>goAccount('profile-settings')}><span className="account-menu-icon">⚙</span><span><b>Settings</b><small>Manage your profile</small></span><i>→</i></button>
          <div className="profile-menu-divider"/><button role="menuitem" className="account-logout" onClick={logout}><span className="account-menu-icon">↪</span><span><b>Log out</b><small>Sign out of this device</small></span></button>
        </div>
      </div>
    </nav>
    <main className="grid gap-4 content-start">
      {error && <p role="alert" className="error-banner">{error}</p>}
      {tab === 'Orders' && done && <p role="status" className="card text-green-700">✅ {done}</p>}
      {tab === 'Genie' && <>
        {!log.length && <div className="genie-welcome"><span className="genie-orb">✦</span><div><span className="eyebrow">YOUR PERSONAL FOOD GUIDE</span><h1>Hi, I’m Genie.</h1><p>Tell me what sounds good and I’ll find the right bite.</p></div>
          <div className="flex flex-wrap gap-2">{['Find vegetarian restaurants near me', 'Suggest dinner under ₹300', 'Find spicy food', 'Show my usual order'].map(s => <button type="button" className="ghost" key={s} onClick={() => setText(s)}>{s}</button>)}</div></div>}
        {log.map((l, i) => l.startsWith('🔧')
          ? <details key={i} className="text-sm text-muted"><summary>{l.split(' ').slice(0, 2).join(' ')}</summary><code className="break-all">{l}</code></details>
          : <p key={i} ref={i === log.length - 1 ? el => el?.scrollIntoView({ block: 'nearest' }) : undefined} className={'whitespace-pre-wrap rounded-2xl p-3 max-w-[85%] ' + (l.startsWith('You: ') ? 'bg-brand text-white justify-self-end' : 'card justify-self-start')}>{l.replace(/^(You|Genie): /, '')}</p>)}
        {busy && <p className="text-muted animate-pulse">Genie is thinking…</p>}
        <form className="chat-composer" onSubmit={e => { e.preventDefault(); send() }}>
          <input value={text} onChange={e => setText(e.target.value)} required maxLength={1000} placeholder="Spicy veg under ₹300…" />
          <button type="button" onClick={listen} aria-label="Speak">🎤</button>
          <button disabled={busy}>{busy ? '…' : 'Send'}</button>
        </form>
        <button onClick={() => run(async () => { await api('/api/chat', 'DELETE'); setLog([]); setPreview(null) })}>New chat (clears limits)</button>
      </>}
      {tab === 'Home' && <section className="hero-card">
        <div className="hero-copy"><span className="eyebrow">A LITTLE JOY, DELIVERED</span><h1>Good food.<br/>Good <em>mood.</em></h1>
        <p>Your next favorite is closer than you think. Find a local bite worth staying in for.</p>
        <form className="home-search" onSubmit={e=>{e.preventDefault();setTab('Restaurants')}}><span>⌕</span><input aria-label="Search restaurants or dishes" placeholder="Search dishes or restaurants" value={query} onChange={e=>setQuery(e.target.value)}/><button>Search</button></form><div className="flex gap-2"><button onClick={() => setTab('Restaurants')}>Explore restaurants <span aria-hidden="true">→</span></button><button className="ghost" onClick={() => setTab('Genie')}>Ask Genie</button></div></div>
        <div className="hero-art" aria-hidden="true"><div className="hero-sun">✳</div><span>🥟</span><b>🍜</b><i>🍋</i></div>
      </section>}
      {tab === 'Home' && <section className="discover-block"><div className="section-heading"><div><span className="eyebrow">WHAT ARE YOU IN THE MOOD FOR?</span><h2>Find your kind of delicious</h2></div></div><div className="cuisine-strip">{[['🍛','Comfort bowls','biryani'],['🥞','South Indian','dosa'],['🍕','Pizza night','pizza'],['🍜','Noodles','noodle'],['🍨','Something sweet','cake']].map(([icon,label,term])=><button key={term} className="cuisine-pill" onClick={()=>{setQuery(term);setTab('Restaurants')}}><span>{icon}</span><b>{label}</b><i>→</i></button>)}</div></section>}
      {tab !== 'Home' && tab !== 'Genie' && <header className="page-heading"><span className="eyebrow">TWIGGY GENIE / {tab.toUpperCase()}</span><h1>{tab === 'Restaurants' ? (menu.length ? 'On the menu' : 'Find your next favorite') : tab === 'For you' ? 'Picked for you' : tab === 'Usuals' ? 'Your usuals' : tab === 'Orders' ? 'Your orders' : tab === 'Group' ? 'Good food, together' : 'Your account'}</h1><p>{tab === 'Restaurants' ? (menu.length ? 'A few good things from this kitchen.' : 'Local kitchens, lovely meals, and a little treat for later.') : tab === 'Orders' ? 'Follow along from the first stir to your front door.' : tab==='For you'?'Suggestions from your meal time, budget and dietary settings.':tab==='Usuals'?'Your previous orders, ready to find again.':tab==='Profile'?'Manage the food settings used for recommendations and safety checks.':'A little something to make your day delicious.'}</p></header>}
      {tab === 'Home' && view && <><div className="section-heading"><div><span className="eyebrow">MADE FOR YOUR MOOD</span><h2>Picked for {view.meal}</h2></div><button className="ghost" onClick={()=>setTab('For you')}>See all →</button></div>{view.dishes?.slice(0,4).map((d:any)=><article key={d.id} className="recommendation-card"><Thumb name={d.name}/><div className="recommendation-copy"><b>{d.name}</b><span>{d.restaurant} · ready in {d.eta_minutes} min</span><small className="recommendation-reason">{d.reason}</small><strong>₹{d.price}</strong></div>{qty(d.id,!!gid)?<Stepper id={d.id} group={!!gid}/>:<button onClick={()=>setQty(d.id,1,!!gid)}>Add</button>}</article>)}</>}
      {tab === 'Home' && featured.length>0 && <><div className="section-heading"><div><span className="eyebrow">LOVED AROUND YOUR CITY</span><h2>Trending restaurants</h2></div><button className="ghost" onClick={()=>setTab('Restaurants')}>Browse all →</button></div><div className="featured-restaurants">{featured.map(r=><button type="button" className="featured-restaurant" key={r.id} onClick={()=>{setSelectedRestaurant(r);run(async()=>setMenu(await api(`/api/restaurants/${r.id}/menu`)));setTab('Restaurants')}}><img src={photo(r.cuisine)} loading="lazy" alt=""/><b>{r.name}</b><span>★ {r.rating} · {r.eta_minutes} min</span></button>)}</div></>}
      {tab === 'Home' && recentOrders.length>0 && <section className="previous-order"><span className="recent-mark">↻</span><div><span className="eyebrow">GOOD TO SEE YOU AGAIN</span><b>Your recent orders are ready to revisit</b><small>Last order #{recentOrders[0].order_id} · ₹{recentOrders[0].total} · {recentOrders[0].status}</small></div><button className="ghost" onClick={()=>setTab('Orders')}>Order history</button></section>}
      {tab === 'Restaurants' && !menu.length && <form className="filter-bar" onSubmit={applyRestaurantFilters}>
        <input aria-label="Search restaurants" placeholder="Search name or cuisine" value={query} onChange={e => setQuery(e.target.value)} />
        <select aria-label="Cuisine" value={cuisineFilter} onChange={e=>setCuisineFilter(e.target.value)}><option value="">All cuisines</option>{['Biryani','Chinese','Desserts','Healthy','North Indian','Seafood','South Indian','Street Food'].map(c=><option key={c}>{c}</option>)}</select>
        <select aria-label="Minimum rating" value={rating} onChange={e => setRating(Number(e.target.value))}>{[0, 3.5, 4, 4.5].map(n => <option key={n} value={n}>{n ? `★ ${n}+` : 'Any rating'}</option>)}</select>
        <select aria-label="Maximum dish price" value={maxPrice} onChange={e=>setMaxPrice(e.target.value)}><option value="">Any budget</option><option value="200">Under ₹200</option><option value="300">Under ₹300</option><option value="500">Under ₹500</option></select>
        <select aria-label="Maximum delivery time" value={maxEta} onChange={e=>setMaxEta(e.target.value)}><option value="">Any delivery time</option><option value="30">Within 30 min</option><option value="45">Within 45 min</option><option value="60">Within 60 min</option></select>
        <select aria-label="Sort restaurants" value={sort} onChange={e => setSort(e.target.value)}><option value="rating">Highest rated</option><option value="eta">Fastest delivery</option><option value="price-low">Price: low to high</option><option value="price-high">Price: high to low</option></select><button>Apply filters</button>
      </form>}
      {tab==='Restaurants'&&!menu.length&&<p className="filter-note">Dietary and allergen safety filters from your profile are applied to every result.</p>}
      {!!paths[tab] && !view && !error && <p className="card animate-pulse text-muted">Loading…</p>}
      {tab === 'Restaurants' && (menu.length
        ? <><button className="ghost justify-self-start" onClick={() => {setMenu([]);setSelectedRestaurant(null)}}>← All restaurants</button>{selectedRestaurant && <div className="menu-banner"><img src={photo(selectedRestaurant.cuisine)} alt=""/><div><span className="eyebrow">{selectedRestaurant.cuisine}</span><h2>{selectedRestaurant.name}</h2><span>★ {selectedRestaurant.rating} · {selectedRestaurant.eta_minutes} min delivery · {selectedRestaurant.is_open?'Open now':'Closed'}</span></div></div>}<div className="menu-list">{menu.map(d => <article key={d.id} className="dish-card"><Thumb name={d.name} />
          <span className="flex-1"><b>{d.name}</b><span className="dish-labels">{d.veg_type === 'veg' ? '🟢 Vegetarian' : d.veg_type === 'egg' ? '🟡 Contains egg' : '🔴 Non-vegetarian'}{d.jain_friendly && ' · Jain friendly'}</span>
            <span className="block text-sm text-muted">Spice {d.spice_level}/5 · Est. {d.eta_minutes} min</span><span className="block text-sm text-muted">Allergens: {d.allergens.join(', ') || 'None listed'}</span><b>₹{d.price}</b></span>
          {qty(d.id,!!gid) ? <Stepper id={d.id} group={!!gid}/> : <button onClick={() => setQty(d.id, 1,!!gid)}>Add</button>}</article>)}</div></>
        : (()=>{const filtered=(view??[]).filter((r:any)=>`${r.name} ${r.cuisine}`.toLowerCase().includes(query.toLowerCase())).sort((x:any,y:any)=>sort==='eta'?x.eta_minutes-y.eta_minutes:sort==='price-low'?x.price_band-y.price_band:sort==='price-high'?y.price_band-x.price_band:y.rating-x.rating);return filtered.length?filtered.map((r:any)=><div key={r.id} className="restaurant-card"><div className="restaurant-photo"><img src={photo(r.cuisine)} alt="" loading="lazy"/><span>{art(r.cuisine+' '+r.name)}</span></div><div className="restaurant-info"><b>{r.name}</b><span className="block text-sm">{r.cuisine} · {'₹'.repeat(Math.max(1,Math.min(4,r.price_band??1)))}{r.is_open===false?' · Closed':' · Open now'}</span><span className="restaurant-meta">★ {r.rating} <i>·</i> {r.eta_minutes} min delivery</span></div><button onClick={() => run(async () => {setSelectedRestaurant(r);setMenu(await api(`/api/restaurants/${r.id}/menu`))})}>View menu</button></div>):<div className="no-results"><span>⌕</span><h2>No matches this time</h2><p>Try a different cuisine, rating, or search term.</p><button className="ghost" onClick={()=>{setQuery('');setRating(0);setCuisineFilter('');setMaxPrice('');setMaxEta('');setSort('rating');run(async()=>setData({tab:'Restaurants',v:await api('/api/restaurants')}))}}>Clear filters</button></div>})())}
      {['For you', 'Usuals'].includes(tab) && (tab === 'Usuals' ? view : view?.dishes)?.map((d: any) => <article key={d.dish_id ?? d.id} className="recommendation-card"><Thumb name={d.name} /><div className="recommendation-copy"><b>{d.name}</b><span>{d.restaurant}{d.times?` · ordered ${d.times} times`:d.eta_minutes?` · ready in ${d.eta_minutes} min`:''}</span>{d.reason&&<small className="recommendation-reason">{d.reason}</small>}<strong>₹{d.price}</strong></div>{qty(d.dish_id??d.id,!!gid)?<Stepper id={d.dish_id??d.id} group={!!gid}/>:<button onClick={() => setQty(d.dish_id ?? d.id, 1,!!gid)}>{tab==='Usuals'?'Reorder':'Add'}</button>}</article>)}
      {tab==='For you'&&view&&!view.dishes?.length&&<div className="no-results"><span>✦</span><h2>No picks right now</h2><p>Try Restaurants to explore what’s available in your city.</p><button onClick={()=>setTab('Restaurants')}>Browse restaurants</button></div>}
      {tab==='Usuals'&&view&&!view.length&&<div className="no-results"><span>↻</span><h2>Your usuals will appear here</h2><p>Order a dish and it’ll be easy to find next time.</p><button onClick={()=>setTab('Restaurants')}>Explore restaurants</button></div>}
      {tab === 'Usuals' && <button onClick={() => run(async () => { await api('/api/preferences', 'DELETE'); await load() })}>Clear memory</button>}
      {tab === 'Group' && !gid && <button onClick={() => run(async () => { location.search = 'group=' + (await api('/api/groups', 'POST')).group_id })}>Start a group order</button>}
      {tab === 'Group' && view && <>
        <section className="group-invite"><div><span className="eyebrow">SHARED TABLE</span><h2>Gather your people</h2><p>Everyone adds their own dishes. The organizer reviews and places the group order.</p></div><button className="ghost" onClick={async()=>{try{await navigator.clipboard.writeText(location.href);setCopyStatus('Link copied!');window.setTimeout(()=>setCopyStatus('Copy invite link'),2200)}catch{setCopyStatus('Copy the link from your address bar')}}}>↗ {copyStatus}</button><code>{location.href}</code></section>
        <div className="group-totals"><article><span>YOUR PERSONAL BASKET</span><b>₹{cart.total??0}</b><small>Your separate cart, including delivery</small></article><article><span>GROUP TOTAL</span><b>₹{view.total}</b><small>{view.items.length} dish selections · includes delivery</small></article></div>
        <div className="section-heading"><div><span className="eyebrow">ORDER TOGETHER</span><h2>Participants & dishes</h2></div><span className="status-chip">● Collecting dishes</span></div>
        {[...new Set(view.items.map((i:any)=>i.participant))].map((participant:any)=><section className="participant-card" key={participant}><div className="participant-heading"><span className="participant-avatar">{view.items.find((i:any)=>i.participant===participant)?.mine?'Y':'P'}</span><div><b>{view.items.find((i:any)=>i.participant===participant)?.mine?'Your selections':`Participant ${participant}`}</b><small>{view.items.filter((i:any)=>i.participant===participant).length} items</small></div><strong>₹{view.items.filter((i:any)=>i.participant===participant).reduce((sum:number,i:any)=>sum+i.price*i.quantity,0)}</strong></div>{view.items.filter((i:any)=>i.participant===participant).map((i:any)=><div key={i.participant+i.dish_id} className="group-line"><Thumb name={i.name}/><span>{i.quantity} × {i.name}</span><b>₹{i.price*i.quantity}</b>{i.mine&&<button className="ghost" aria-label={`Remove ${i.name}`} onClick={()=>setQty(i.dish_id,0,true)}>Remove</button>}</div>)}</section>)}
        {!view.items.length&&<div className="no-results"><span>🍽️</span><h2>Your shared table is ready</h2><p>Invite friends, then add dishes from Restaurants.</p><button onClick={()=>setTab('Restaurants')}>Browse restaurants</button></div>}
        {view.organizer && <button onClick={() => run(async () => {
          const p = await api(`/api/groups/${gid}/preview`, 'POST')
          if (!confirm(p.items.map((i: any) => `${i.quantity}× ${i.name}`).join(', ') + `. Order for ₹${p.total}?`)) return
          await api(`/api/groups/${gid}/order`, 'POST', { confirmation_id: p.confirmation_id, confirm_high_value: p.total > 2000 })
          location.href = location.pathname
        })}>Review and order</button>}
      </>}
      {tab === 'Orders' && view?.map((o: any) => <article className="order-card" key={o.order_id}>
        <div className="order-top"><div><span className="eyebrow">ORDER #{o.order_id}</span><small>{o.placed?new Date(o.placed*1000).toLocaleString():''}</small></div><span className={`order-status status-${o.status.toLowerCase()}`}>{o.status.replaceAll('_',' ')}</span></div>
        <div className="order-items">{o.items.map((i:any)=><span key={i.dish_id}>{i.quantity}× {i.name}</span>)}</div>
        <div className="order-progress">{['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].map((s:string,index:number)=><div key={s} className={`${['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].indexOf(o.status)>=index?'reached':''} ${o.status==='CANCELLED'?'cancelled':''}`}><i/><small>{s.replaceAll('_',' ')}</small></div>)}</div>
        <div className="order-bottom"><b>Total ₹{o.total}</b><button className="ghost" onClick={()=>setOpenOrderId(openOrderId===o.order_id?null:o.order_id)}>{openOrderId===o.order_id?'Hide details':'View details'}</button><button className="ghost" onClick={()=>reorder(o)}>Reorder</button>{['PLACED','ACCEPTED'].includes(o.status) && <button className="cancel-button" onClick={() => run(async () => { await api(`/api/orders/${o.order_id}/cancel`, 'POST'); await load() })}>Cancel order</button>}</div>
        {openOrderId===o.order_id&&<div className="order-details">{o.items.map((i:any)=><div key={i.dish_id}><span>{i.quantity} × {i.name}</span><b>₹{i.price*i.quantity}</b></div>)}</div>}
      </article>)}
      {tab==='Orders'&&view&&!view.length&&<div className="no-results"><span>🧾</span><h2>No orders yet</h2><p>Your orders and delivery updates will appear here.</p><button onClick={()=>setTab('Restaurants')}>Find something delicious</button></div>}
        {tab === 'Profile' && view && <><section id="account-overview" className="account-overview"><div className="account-avatar">{initials}</div><div className="account-intro"><span className="eyebrow">YOUR ACCOUNT</span><h2>{accountName}</h2><p>{accountProfile?.email||'Your profile and food preferences'}</p></div><button className="ghost" onClick={()=>document.getElementById('food-preferences')?.scrollIntoView({behavior:'smooth',block:'center'})}>Edit preferences ↓</button><div className="account-facts"><div><span>DELIVERY CITY</span><b>{view.city}</b></div><div><span>DIET</span><b className="capitalize">{view.diet}</b></div><div><span>ORDER BUDGET</span><b>₹{view.budget}</b></div><div><span>ALLERGIES</span><b>{view.allergens?.length?view.allergens.join(', '):'None added'}</b></div></div></section><form id="food-preferences" className="profile-card grid gap-3" onSubmit={e => { const f = form(e); setProfileSaved(false); run(async () => { await api('/api/profile', 'PUT', f); await load(); setAccountProfile(await api('/api/profile')); setProfileSaved(true) }) }}><div id="profile-settings"><span className="eyebrow">PREFERENCES & DELIVERY</span><h2>Update your details</h2><p className="text-muted">Diet and allergy settings are checked when menus and recommendations load.</p></div><ProfileFields p={view} />{profileSaved&&<p role="status" className="auth-success">Your preferences are saved.</p>}<button>Save changes</button></form></>}
    </main>
    <aside id="cart" className="cart-panel card self-start md:sticky md:top-20 grid gap-3">
      <div className="cart-heading"><div><span className="eyebrow">READY WHEN YOU ARE</span><h2>{gid?'Personal basket':'Your basket'}</h2></div><span className="cart-count">{cart.items.reduce((n: number, i: any) => n + i.quantity, 0)}</span></div>
      {!cart.items.length && <div className="empty-cart"><span>🛍️</span><b>Your basket is waiting</b><p className="text-muted">Pick something lovely and it’ll show up here.</p></div>}
      {cart.items.map((i: any) => <div key={i.dish_id} className="flex gap-2 items-center"><Thumb name={i.name} />
        <span className="flex-1">{i.name}<span className="block text-sm text-muted">₹{i.price} each</span><Stepper id={i.dish_id} /></span>
        <span className="text-right">₹{i.price * i.quantity}<button className="ghost block text-xs" onClick={() => setQty(i.dish_id, 0)}>Remove</button></span></div>)}
      {!!cart.items.length && <><Bill c={cart} />
        <button onClick={() => run(async () => setPreview(await api('/api/orders/preview', 'POST')))}>Review order</button>
        <button className="ghost" onClick={() => { setTab('Restaurants'); setMenu([]) }}>Continue shopping</button><p className="cart-note">🔒 Secure checkout · Freshly made to order</p></>}
    </aside>
    {preview && <div role="dialog" aria-modal="true" aria-label="Confirm order" className="fixed inset-0 z-20 bg-black/50 grid place-items-center p-4">
      <div className="card w-full max-w-md max-h-[90vh] overflow-y-auto grid gap-2">
        <h2 className="font-bold text-xl">Confirm your order</h2>
        {preview.items.map((i: any) => <p key={i.dish_id} className="flex justify-between"><span>{i.quantity} × {i.name}</span><span>₹{i.price * i.quantity}</span></p>)}
        <Bill c={preview} />
        <p className="text-xs text-muted break-all">Confirmation ID: {preview.confirmation_id} (expires 5 minutes after preview)</p>
        {preview.total > 2000 && <label className="flex gap-2"><input type="checkbox" className="!w-auto" checked={high} onChange={e => setHigh(e.target.checked)} />This order is over ₹2,000. I confirm the amount.</label>}
        <p className="text-red-600">{error}</p>
        <button disabled={placing || (preview.total > 2000 && !high)} onClick={place}>{placing ? 'Placing…' : 'Confirm order'}</button>
        <button className="ghost" disabled={placing} onClick={() => setPreview(null)}>Back to cart</button>
      </div></div>}
  </div>
}
createRoot(document.getElementById('root')!).render(<App />)
