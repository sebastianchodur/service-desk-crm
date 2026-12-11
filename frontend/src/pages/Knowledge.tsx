import { useState } from 'react'
import { api, refreshAll, useData, type Ref } from '../api'
import { date } from '../format'
import { Button, Empty, Field, Input, Link, Loading, Modal, PageHeader, Select, Textarea, go, toast, useMeta, useNames } from '../ui'

type Article = {
  id: number
  title: string
  category: string
  department_id: number
  status: string
  visibility: string
  author: Ref | null
  views: number
  helpful: number
  not_helpful: number
  updated_at: string
  excerpt: string
  body?: string
}

export function Knowledge({ articleId }: { articleId: number | null }) {
  const meta = useMeta()
  const names = useNames()
  const [f, setF] = useState({ q: '', category: '', department_id: '', status: '' })
  const [edit, setEdit] = useState<Article | 'new' | null>(null)
  const { data } = useData<{ items: Article[]; categories: string[] }>('/articles', f)
  if (articleId) return <ArticleView id={articleId} onEdit={setEdit} edit={edit} />
  const byDept = meta.departments
    .map((d) => [d, (data?.items ?? []).filter((a) => a.department_id === d.id)] as const)
    .filter(([, items]) => items.length)
  return (
    <div>
      <PageHeader
        title="Znalostná báza"
        sub="Postupy a návody pre agentov, časť z nich je verejná pre zákazníkov"
        actions={
          <Button kind="primary" onClick={() => setEdit('new')}>
            Nový článok
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} placeholder="Hľadať v návodoch, napr. E12" className="w-full sm:w-72" aria-label="Hľadať článok" />
        <Select ariaLabel="Oddelenie" value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })} placeholder="Všetky oddelenia" options={meta.departments.map((d) => [d.id, d.name])} />
        <Select ariaLabel="Kategória" value={f.category} onChange={(v) => setF({ ...f, category: v })} placeholder="Všetky kategórie" options={(data?.categories ?? []).map((c) => [c, c])} />
        <Select ariaLabel="Stav" value={f.status} onChange={(v) => setF({ ...f, status: v })} placeholder="Publikované aj koncepty" options={[['published', 'Publikované'], ['draft', 'Koncepty']]} />
      </div>
      {!data ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <Empty>Nič sa nenašlo.</Empty>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {byDept.map(([d, items]) => (
            <section key={d.id} className="rounded border border-line bg-panel">
              <h2 className="border-b border-line px-4 py-2.5 font-semibold">{names.dept(d.id)}</h2>
              <ul className="divide-y divide-line">
                {items.map((a) => (
                  <li key={a.id} className="px-4 py-2.5">
                    <Link to={`/kb/${a.id}`} className="font-semibold">
                      {a.title}
                    </Link>
                    <div className="text-[13px] text-muted">
                      {a.category}, {a.views} zobrazení, {a.helpful} užitočné
                      {a.status === 'draft' && ', koncept'}
                      {a.visibility === 'public' && ', verejný'}
                    </div>
                    <p className="mt-0.5 line-clamp-2 text-[13px]">{a.excerpt}</p>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      {edit && <Editor article={edit === 'new' ? null : edit} categories={data?.categories ?? []} onClose={() => setEdit(null)} />}
    </div>
  )
}

function ArticleView({ id, onEdit, edit }: { id: number; onEdit: (a: Article | null) => void; edit: Article | 'new' | null }) {
  const names = useNames()
  const { data: a } = useData<Article>(`/articles/${id}`)
  const [voted, setVoted] = useState(false)
  if (!a || a.id !== id) return <Loading />
  const vote = async (helpful: boolean) => {
    await api(`/articles/${id}/feedback`, { method: 'POST', query: { helpful } })
    setVoted(true)
    toast('Ďakujeme za spätnú väzbu')
  }
  return (
    <div className="max-w-3xl">
      <div className="mb-1 text-muted">
        <Link to="/kb">Znalostná báza</Link> / {a.category}
      </div>
      <PageHeader
        title={a.title}
        sub={`${names.dept(a.department_id)}, ${a.author?.name}, upravené ${date(a.updated_at)}. ${a.status === 'draft' ? 'Koncept' : 'Publikované'}, ${a.visibility === 'public' ? 'verejné' : 'len interne'}.`}
        actions={<Button onClick={() => onEdit(a)}>Upraviť</Button>}
      />
      <article className="whitespace-pre-line rounded border border-line bg-panel p-5 leading-relaxed">{a.body}</article>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-muted">
        {voted ? (
          'Hlas zaznamenaný.'
        ) : (
          <>
            Pomohol vám článok?
            <Button small onClick={() => vote(true)}>
              Áno
            </Button>
            <Button small onClick={() => vote(false)}>
              Nie
            </Button>
          </>
        )}
        <span className="ml-auto num">
          {a.views} zobrazení, {a.helpful} áno, {a.not_helpful} nie
        </span>
      </div>
      {edit && edit !== 'new' && <Editor article={edit} categories={[a.category]} onClose={() => onEdit(null)} />}
    </div>
  )
}

function Editor({ article, categories, onClose }: { article: Article | null; categories: string[]; onClose: () => void }) {
  const meta = useMeta()
  const [f, setF] = useState({
    title: article?.title ?? '',
    category: article?.category ?? categories[0] ?? 'Všeobecné',
    department_id: String(article?.department_id ?? meta.me.department_id),
    body: article?.body ?? '',
    status: article?.status ?? 'draft',
    visibility: article?.visibility ?? 'internal',
  })
  const save = async () => {
    try {
      const body = { ...f, department_id: Number(f.department_id) }
      const r = await api<Article>(article ? `/articles/${article.id}` : '/articles', { method: article ? 'PUT' : 'POST', body })
      toast('Článok uložený')
      onClose()
      refreshAll()
      go(`/kb/${r.id}`)
    } catch (e) {
      toast((e as Error).message, true)
    }
  }
  return (
    <Modal title={article ? 'Upraviť článok' : 'Nový článok'} onClose={onClose} wide>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Názov" className="sm:col-span-2">
          <Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        </Field>
        <Field label="Oddelenie">
          <Select value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })} options={meta.departments.map((d) => [d.id, d.name])} />
        </Field>
        <Field label="Kategória">
          <Input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} list="kb-cats" />
          <datalist id="kb-cats">
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </Field>
        <Field label="Stav">
          <Select value={f.status} onChange={(v) => setF({ ...f, status: v })} options={[['draft', 'Koncept'], ['published', 'Publikované']]} />
        </Field>
        <Field label="Viditeľnosť">
          <Select value={f.visibility} onChange={(v) => setF({ ...f, visibility: v })} options={[['internal', 'Len interne'], ['public', 'Aj pre zákazníkov']]} />
        </Field>
        <Field label="Text" className="sm:col-span-2">
          <Textarea rows={10} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button onClick={onClose}>Zrušiť</Button>
        <Button kind="primary" disabled={f.title.length < 3 || f.body.length < 3} onClick={save}>
          Uložiť
        </Button>
      </div>
    </Modal>
  )
}
