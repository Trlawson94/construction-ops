import {useEffect, useState, type FormEvent} from 'react';
import {ClipboardCheck, HardHat, LogOut, Network, BarChart3, FolderKanban, UserPlus} from 'lucide-react';
import {imageBlob, request} from './api';

export type User = {id: number; name: string; role: string};
type Node = User & {parent_id: number | null; email?: string};
type ProjectOption = {id: number; name: string};
type Submission = {
 id: number; project: string; author: string; summary: string;
 status: 'pending' | 'approved' | 'rejected'; created_at: string; image_ids: number[];
};

export const roleName = (role: string) => ({
 org_admin: 'Organization Admin', pm: 'Project Manager', field_hand: 'Field Hand',
 admin: 'Admin', estimator: 'Estimator', viewer: 'Viewer',
}[role] || role);
const errorMessage = (error: unknown) => error instanceof Error ? error.message : String(error);
const post = (body: unknown) => ({method: 'POST', body: JSON.stringify(body)});

function Branch({node, nodes, user}: {node: Node; nodes: Node[]; user: User}) {
 const children = nodes.filter(item => item.parent_id === node.id);
 return <li>
  <div className={`org-node ${user.id === node.id ? 'org-node-current' : ''}`}>
   <span className="subtle">{roleName(node.role)}{user.id === node.id && ' · You'}</span>
   <strong>{node.name}</strong>
   {node.email && <span className="subtle">{node.email}</span>}
  </div>
  {children.length > 0 && <ul>{children.map(child => <Branch key={child.id} node={child} nodes={nodes} user={user}/>)}</ul>}
 </li>;
}

export function OrgChart({token, user}: {token: string; user: User}) {
 const [nodes, setNodes] = useState<Node[]>();
 const [message, setMessage] = useState('');
 const [busy, setBusy] = useState(false);
 const childRole = user.role === 'org_admin' ? 'Project Manager' : 'Field Hand';
 const canAdd = user.role === 'org_admin' || user.role === 'pm';
 useEffect(() => {
  let active = true;
  request<Node[]>('/organization/chart', {}, token)
   .then(data => {if (active) setNodes(data)})
   .catch(error => {if (active) setMessage(errorMessage(error))});
  return () => {active = false};
 }, [token]);
 async function addAccount(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  const form = event.currentTarget;
  setBusy(true);
  setMessage('');
  try {
   const account = Object.fromEntries(new FormData(form));
   const created = await request<User>('/organization/accounts', post(account), token);
   setNodes(previous => [...(previous ?? []), {...created, parent_id: user.id, email: String(account.email).trim().toLowerCase()}]);
   form.reset();
   setMessage(`${created.name} was added to your reporting line.`);
  } catch (error) {
   setMessage(errorMessage(error));
  } finally {
   setBusy(false);
  }
 }
 return <div className="stack">
  <section className="panel">
   <h2>{user.role === 'field_hand' ? 'Your reporting line' : 'Reporting structure'}</h2>
   {nodes ? <ul className="org-tree" aria-label="Reporting structure">
    {nodes.filter(node => node.parent_id === null).map(node => <Branch key={node.id} node={node} nodes={nodes} user={user}/>)}
   </ul> : !message && <p role="status">Loading org chart…</p>}
  </section>
  {canAdd && nodes && <form className="panel stack" onSubmit={addAccount}>
   <h2>Add {childRole}</h2>
   <div className="grid3">
    <label>Display name<input name="display_name" required maxLength={120}/></label>
    <label>Email<input name="email" type="email" required maxLength={255}/></label>
    <label>Initial password<input name="password" autoComplete="new-password" type="password" minLength={12} maxLength={128} required/></label>
   </div>
   <div><button className="primary" disabled={busy}><UserPlus size={16}/> Add {childRole}</button></div>
  </form>}
  {message && <div className="notice" role="status">{message}</div>}
 </div>;
}

function Reporting({token}: {token: string}) {
 type Report = {project_count: number; quote_count: number; members: Record<string, number>; submissions: Record<string, number>};
 const [report, setReport] = useState<Report>();
 const [error, setError] = useState('');
 useEffect(() => {
  request<Report>('/organization/reporting', {}, token).then(setReport).catch(e => setError(errorMessage(e)));
 }, [token]);
 if (!report) return <p role="status">{error || 'Loading reports…'}</p>;
 const metrics = [
  ['Projects', report.project_count], ['Saved quotes', report.quote_count],
  ['Project Managers', report.members.pm], ['Field Hands', report.members.field_hand],
  ['Pending submissions', report.submissions.pending], ['Approved submissions', report.submissions.approved],
  ['Rejected submissions', report.submissions.rejected],
 ] as const;
 return <div className="grid3">{metrics.map(([label, value]) => <section className="panel report-metric" key={label}>
  <h2>{label}</h2><strong>{value ?? 0}</strong>
 </section>)}</div>;
}

function ProjectAssignments({token}: {token: string}) {
 type ManagedProject = ProjectOption & {manager_ids: number[]};
 const [projects, setProjects] = useState<ManagedProject[]>();
 const [managers, setManagers] = useState<Node[]>([]);
 const [message, setMessage] = useState('');
 const [busy, setBusy] = useState(false);
 useEffect(() => {
  Promise.all([
   request<ManagedProject[]>('/organization/projects', {}, token),
   request<Node[]>('/organization/chart', {}, token),
  ]).then(([items, nodes]) => {
   setProjects(items);
   setManagers(nodes.filter(node => node.role === 'pm'));
  }).catch(e => setMessage(errorMessage(e)));
 }, [token]);
 async function assign(event: FormEvent<HTMLFormElement>, projectId: number) {
  event.preventDefault();
  const managerId = Number(new FormData(event.currentTarget).get('manager'));
  if (!managerId) return;
  setBusy(true);
  setMessage('');
  try {
   await request(`/organization/projects/${projectId}/managers/${managerId}`, {method: 'PUT'}, token);
   setProjects(previous => previous?.map(item => item.id === projectId
    ? {...item, manager_ids: [...new Set([...item.manager_ids, managerId])]} : item));
   setMessage('Project manager assigned.');
  } catch (error) {
   setMessage(errorMessage(error));
  } finally {
   setBusy(false);
  }
 }
 return <div className="stack">
  {message && <div className="notice" role="status">{message}</div>}
  {!projects && !message && <p role="status">Loading projects…</p>}
  {projects?.length === 0 && <section className="panel">Projects appear here after a Project Manager creates one.</section>}
  {projects?.map(project => {
   const assigned = managers.filter(manager => project.manager_ids.includes(manager.id));
   const available = managers.filter(manager => !project.manager_ids.includes(manager.id));
   return <section className="panel" key={project.id}>
    <h2>{project.name}</h2>
    <p>{assigned.length ? assigned.map(manager => manager.name).join(', ') : 'No Project Managers assigned'}</p>
    {available.length > 0 && <form className="inline-form" onSubmit={event => assign(event, project.id)}>
     <select name="manager" aria-label="Project Manager" required defaultValue="">
      <option value="" disabled>Select a Project Manager</option>
      {available.map(manager => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
     </select>
     <button className="secondary" disabled={busy}>Assign</button>
    </form>}
   </section>;
  })}
 </div>;
}

function Photo({token, submission, id, index}: {token: string; submission: number; id: number; index: number}) {
 const [url, setUrl] = useState('');
 const [error, setError] = useState('');
 const [loading, setLoading] = useState(false);
 useEffect(() => () => {if (url) URL.revokeObjectURL(url)}, [url]);
 useEffect(() => {
  if (!loading) return;
  let active = true;
  imageBlob(`/field/submissions/${submission}/images/${id}`, token)
   .then(blob => {if (active) setUrl(URL.createObjectURL(blob))})
   .catch(e => {if (active) setError(errorMessage(e))})
   .finally(() => {if (active) setLoading(false)});
  return () => {active = false};
 }, [loading, id, submission, token]);
 return url ? <a href={url} target="_blank" rel="noreferrer"><img className="submission-photo" src={url} alt={`Jobsite photo ${index + 1}`}/></a>
  : <button className="secondary" disabled={loading} onClick={() => {setError(''); setLoading(true)}}>
   {error ? `Retry photo ${index + 1}` : loading ? 'Loading photo…' : `View photo ${index + 1}`}
  </button>;
}

export function Submissions({token, review}: {token: string; review: boolean}) {
 const [items, setItems] = useState<Submission[]>();
 const [projects, setProjects] = useState<ProjectOption[]>();
 const [message, setMessage] = useState('');
 const [busy, setBusy] = useState(false);
 const loadSubmissions = () => request<Submission[]>('/field/submissions', {}, token);
 useEffect(() => {
  request<Submission[]>('/field/submissions', {}, token).then(setItems).catch(e => setMessage(errorMessage(e)));
  if (!review) request<ProjectOption[]>('/field/projects', {}, token).then(setProjects).catch(e => setMessage(errorMessage(e)));
 }, [review, token]);
 async function submit(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  const form = event.currentTarget;
  const body = new FormData(form);
  const photos = body.getAll('images') as File[];
  if (photos.length > 5 || photos.some(photo => photo.size > 8 * 1024 * 1024)) {
   setMessage('Choose up to five images of 8 MB each.');
   return;
  }
  setBusy(true);
  setMessage('');
  try {
   await request('/field/submissions', {method: 'POST', body}, token);
   form.reset();
   setMessage('Submitted for review.');
   setItems(await loadSubmissions());
  } catch (error) {
   setMessage(errorMessage(error));
  } finally {
   setBusy(false);
  }
 }
 async function decide(id: number, status: 'approved' | 'rejected') {
  setBusy(true);
  setMessage('');
  try {
   await request(`/field/submissions/${id}`, {method: 'PATCH', body: JSON.stringify({status})}, token);
   setItems(previous => previous?.map(item => item.id === id ? {...item, status} : item));
  } catch (error) {
   setMessage(errorMessage(error));
   try {setItems(await loadSubmissions())} catch { /* Keep the review error visible. */ }
  } finally {
   setBusy(false);
  }
 }
 return <div className="stack">
  {!review && projects && (projects.length ? <form className="panel stack" onSubmit={submit}>
   <h2>New jobsite update</h2>
   <label>Project<select name="project_id" required defaultValue="">
    <option value="" disabled>Select a project</option>
    {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
   </select></label>
   <label>Summary<textarea name="summary" required rows={4} maxLength={5000}/></label>
   <label>Photos<input name="images" type="file" accept="image/jpeg,image/png,image/webp" multiple required/>
    <span className="hint">Upload 1–5 JPEG, PNG, or WebP photos, up to 8 MB each.</span>
   </label>
   <div><button className="primary" disabled={busy}>Submit for review</button></div>
  </form> : <section className="panel">Your Project Manager has no eligible projects yet.</section>)}
  {message && <div className="notice" role="status">{message}</div>}
  {!items && !message && <p role="status">Loading submissions…</p>}
  {items?.length === 0 && <section className="panel">No submissions yet.</section>}
  {items?.map(item => <article className="panel" key={item.id}>
   <div className="section-title">
    <h2>{item.project}</h2><span className={`submission-status ${item.status}`}>{item.status}</span>
   </div>
   <span className="subtle">{review && `${item.author} · `}{new Date(item.created_at).toLocaleString()}</span>
   <p className="submission-summary">{item.summary}</p>
   <div className="submission-actions">
    {item.image_ids.map((id, index) => <Photo key={id} token={token} submission={item.id} id={id} index={index}/>)}
   </div>
   {review && item.status === 'pending' && <div className="submission-actions review-actions">
    <button className="primary" disabled={busy} onClick={() => decide(item.id, 'approved')}>Approve</button>
    <button className="secondary" disabled={busy} onClick={() => decide(item.id, 'rejected')}>Reject</button>
   </div>}
  </article>)}
 </div>;
}

export function TeamWorkspace({token, user, logout}: {token: string; user: User; logout: () => void}) {
 const [view, setView] = useState('chart');
 const tabs = user.role === 'org_admin'
  ? [{id: 'chart', label: 'Org Chart', icon: Network}, {id: 'projects', label: 'Projects', icon: FolderKanban}, {id: 'reports', label: 'Reporting', icon: BarChart3}]
  : [{id: 'chart', label: 'Org Chart', icon: Network}, {id: 'submissions', label: 'Submissions', icon: ClipboardCheck}];
 return <div className="layout">
  <aside>
   <div className="brand"><HardHat size={25}/> FieldQuote <span>CRM</span></div>
   <div className="aside-head">WORKSPACE</div>
   <nav aria-label="Workspace">{tabs.map(({id, label, icon: Icon}) => <button key={id} className={`nav ${id === view ? 'active' : ''}`} aria-current={id === view ? 'page' : undefined} onClick={() => setView(id)}><Icon size={18}/>{label}</button>)}</nav>
   <div className="sidebar-bottom"><span>{user.name}</span><button className="nav" onClick={logout}><LogOut size={18}/> Sign out</button></div>
  </aside>
  <main className="main team-main">
   <header className="topbar"><div><div className="eyebrow">{roleName(user.role)}</div><h1>{tabs.find(tab => tab.id === view)?.label}</h1></div></header>
   {view === 'chart' && <OrgChart token={token} user={user}/>}
   {view === 'projects' && <ProjectAssignments token={token}/>}
   {view === 'reports' && <Reporting token={token}/>}
   {view === 'submissions' && <Submissions token={token} review={false}/>}
  </main>
 </div>;
}
