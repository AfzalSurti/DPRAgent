import { createContext, useContext, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { api } from './api'
import Login from './pages/Login'
import Home from './pages/Home'
import Projects from './pages/Projects'
import Project from './pages/Project'
import ReportsHub from './pages/ReportsHub'
import ReportDesk from './pages/ReportDesk'
import ReviewQueue from './pages/ReviewQueue'
import Roles from './pages/Roles'
import Lessons from './pages/Lessons'
import Users from './pages/Users'
import Admin from './pages/Admin'
import Account from './pages/Account'

const Ctx = createContext(null)
export const useMe = () => useContext(Ctx)
const RANK = { field: 0, member: 1, pm: 2, dgm: 3, admin: 4 }
export const can = (me, level) => me && RANK[me.access] >= RANK[level]

export default function App() {
  const [me, setMe] = useState(undefined)
  const [inboxCount, setInboxCount] = useState(0)
  useEffect(() => { api.get('/auth/me').then(setMe).catch(() => setMe(null)) }, [])
  useEffect(() => {
    if (!me) return
    const load = () => api.get('/inbox').then((x) => setInboxCount(x.length)).catch(() => {})
    load()
    const t = setInterval(load, 60000)
    return () => clearInterval(t)
  }, [me])
  if (me === undefined) return null
  if (!me) return <Routes><Route path="*" element={<Login onLogin={setMe} />} /></Routes>
  return (
    <Ctx.Provider value={{ me, setMe, refreshInbox: () => api.get('/inbox').then((x) => setInboxCount(x.length)) }}>
      <div className="shell">
        <Rail me={me} inboxCount={inboxCount} onLogout={() => setMe(null)} />
        <main className="main">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/projects" element={<Projects />} />
            <Route path="/projects/:pid/*" element={<Project />} />
            <Route path="/reports" element={<ReportsHub />} />
            <Route path="/reports/:type" element={<ReportDesk />} />
            <Route path="/review" element={<ReviewQueue />} />
            <Route path="/roles" element={<Roles />} />
            <Route path="/lessons" element={<Lessons />} />
            <Route path="/users" element={<Users />} />
            <Route path="/admin" element={<Admin />} />
            <Route path="/account" element={<Account />} />
            <Route path="/login" element={<Navigate to="/" />} />
            <Route path="*" element={<div className="page"><h1>Page not found</h1><p><NavLink to="/">Go to My work</NavLink></p></div>} />
          </Routes>
        </main>
      </div>
    </Ctx.Provider>
  )
}

function Rail({ me, inboxCount, onLogout }) {
  const nav = useNavigate()
  const logout = async () => { await api.post('/auth/logout'); onLogout(); nav('/') }
  return (
    <aside className="rail">
      <div className="brand">
        <span className="stone" aria-hidden />
        <div><b>DPR Studio</b><small>Geo Designs &amp; Research</small></div>
      </div>
      <nav className="nav">
        <NavLink to="/" end>My work {inboxCount > 0 && <span className="badge">{inboxCount}</span>}</NavLink>
        <NavLink to="/projects">Projects</NavLink>
        <NavLink to="/reports">Reports</NavLink>
        <NavLink to="/review">Review queue</NavLink>
        <div className="group">Company</div>
        <NavLink to="/roles">Roles &amp; bots</NavLink>
        <NavLink to="/lessons">Lessons</NavLink>
        {can(me, 'admin') && <NavLink to="/users">People</NavLink>}
        {can(me, 'dgm') && <NavLink to="/admin">Model &amp; cost</NavLink>}
      </nav>
      <div className="me">
        <b>{me.name}</b>
        <span className="muted">{me.roles?.length ? me.roles.join(', ') : me.access}</span>
        <div className="row"><NavLink to="/account" style={{ color: '#9AA3AD' }}>Password</NavLink><button className="ghost" onClick={logout}>Sign out</button></div>
      </div>
    </aside>
  )
}
