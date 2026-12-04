import { motion, useInView } from 'framer-motion'
import { ArrowRight, BookOpen, Brain, CloudSun, Coins, Database, Droplets, Layers, Pentagon, Satellite, Scale, Sprout } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import CropIcon from '../components/CropIcon.jsx'
import TopBar from '../components/TopBar.jsx'
import { getModel } from '../lib/api.js'
import { pct } from '../lib/agro.js'

const ease = [0.2, 0.7, 0.2, 1]

function Reveal({ children, delay = 0, className = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref, { once: true, margin: '-80px' })
  return (
    <motion.div ref={ref} className={className} initial={{ opacity: 0, y: 30 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.9, delay, ease }}>
      {children}
    </motion.div>
  )
}

function Block({ kicker, title, children, note }) {
  return (
    <Reveal className="rounded-3xl border border-white/[0.08] bg-white/[0.02] p-6 md:p-8">
      <div className="kicker">{kicker}</div>
      <h2 className="display mt-2 text-[36px] md:text-[44px]">{title}</h2>
      {note && <p className="mt-2 max-w-[78ch] text-[13.5px] leading-relaxed text-bone/55">{note}</p>}
      <div className="mt-7">{children}</div>
    </Reveal>
  )
}

const PIPE = [
  { icon: Pentagon, t: 'Field polygon', d: 'Farmer marks the plot on satellite imagery' },
  { icon: CloudSun, t: 'NASA POWER', d: '30-yr climate for the months the crop is in the field' },
  { icon: Layers, t: 'SoilGrids 1 km', d: 'pH, carbon, N, texture, CEC — same layer as training' },
  { icon: Brain, t: 'District model', d: 'Gradient boosting on 700+ districts of Govt. statistics' },
  { icon: Droplets, t: 'FAO-56 water', d: 'Crop coefficients × your field ET₀ − effective rain' },
  { icon: Coins, t: 'MSP economics', d: '2026-27 MSP, cost from official margins' },
  { icon: Scale, t: 'Your goal', d: 'Balanced · profit · save water · low cost' },
]

function Pipeline() {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-7">
      {PIPE.map((p, i) => (
        <Reveal key={p.t} delay={i * 0.07} className="relative">
          <div className={`h-full rounded-2xl border p-4 ${i === 3 ? 'border-leaf/40 bg-leaf/[0.07]' : 'border-white/[0.08] bg-ink-900/60'}`}>
            <p.icon size={18} className={i === 3 ? 'text-leaf' : 'text-bone/60'} />
            <div className="mt-3 text-[13.5px] font-medium">{p.t}</div>
            <div className="mt-1 text-[11.5px] leading-snug text-bone/45">{p.d}</div>
          </div>
          {i < PIPE.length - 1 && <ArrowRight size={14} className="absolute -right-[11px] top-1/2 z-10 hidden -translate-y-1/2 text-leaf/60 md:block" />}
        </Reveal>
      ))}
    </div>
  )
}

function Bar({ v, lo = 0, hi = 1, on, invert }) {
  const w = Math.max(0, Math.min(1, (v - lo) / (hi - lo)))
  return (
    <div className="h-1.5 w-24 overflow-hidden rounded-full bg-white/[0.07]">
      <motion.div className={`h-full rounded-full ${on ? 'bg-leaf' : 'bg-bone/40'}`} initial={{ width: 0 }} whileInView={{ width: `${(invert ? 1 - w : w) * 100}%` }} viewport={{ once: true }} transition={{ duration: 1, ease }} />
    </div>
  )
}

function ClfBoard({ rows, selected }) {
  const cols = [['roc_auc', 'ROC-AUC'], ['avg_precision', 'Avg. precision'], ['precision_at_3', 'Precision @3'], ['top1_is_main_crop', 'Top-1 = main crop']]
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[860px] text-left text-[13px]">
        <thead>
          <tr className="kicker border-b border-white/10 text-[10px]">
            <th className="py-3 pr-4 font-normal">Approach</th>
            {cols.map(([, l]) => <th key={l} className="py-3 pr-4 font-normal">{l}</th>)}
            <th className="py-3 pr-4 font-normal text-wheat">Punjab P@3 · top-1</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const on = r.id === selected
            const base = r.id === 'national' || r.id === 'state_prior'
            return (
              <motion.tr key={r.id} initial={{ opacity: 0, x: -10 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.06 }}
                className={`border-b border-white/[0.05] ${on ? 'text-leaf' : base ? 'text-bone/55' : ''}`}>
                <td className="py-3.5 pr-4">{r.model}{on && <span className="ml-2 rounded-full bg-leaf px-2 py-0.5 text-[10px] font-semibold text-ink-950">SERVED</span>}</td>
                {cols.map(([k]) => (
                  <td key={k} className="py-3.5 pr-4"><div className="flex items-center gap-3"><Bar v={r[k]} lo={k === 'roc_auc' ? 0.5 : 0} on={on} /><span className="num text-[12px]">{r[k].toFixed(3)}</span></div></td>
                ))}
                <td className="num py-3.5 pr-4 text-wheat">{pct(r.punjab.precision_at_3)} · {pct(r.punjab.top1_is_main_crop)}</td>
              </motion.tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function YieldBoard({ rows, selected }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-[13px]">
        <thead>
          <tr className="kicker border-b border-white/10 text-[10px]">
            <th className="py-3 pr-4 font-normal">Approach</th><th className="py-3 pr-4 font-normal">Median % error</th>
            <th className="py-3 pr-4 font-normal">Within ±20%</th><th className="py-3 pr-4 font-normal text-wheat">Punjab median error</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const on = r.id === selected
            return (
              <tr key={r.id} className={`border-b border-white/[0.05] ${on ? 'text-leaf' : r.id === 'y_national' || r.id === 'y_state' ? 'text-bone/55' : ''}`}>
                <td className="py-3.5 pr-4">{r.model}{on && <span className="ml-2 rounded-full bg-leaf px-2 py-0.5 text-[10px] font-semibold text-ink-950">SERVED</span>}</td>
                <td className="py-3.5 pr-4"><div className="flex items-center gap-3"><Bar v={r.mape} lo={0} hi={0.5} on={on} invert /><span className="num">{pct(r.mape, 1)}</span></div></td>
                <td className="py-3.5 pr-4"><div className="flex items-center gap-3"><Bar v={r.within_20pct} on={on} /><span className="num">{pct(r.within_20pct)}</span></div></td>
                <td className="num py-3.5 pr-4 text-wheat">{pct(r.punjab.mape, 1)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function PerCrop({ auc, crops }) {
  const rows = Object.entries(auc).sort((a, b) => b[1] - a[1])
  return (
    <div className="grid gap-x-10 gap-y-2.5 md:grid-cols-2">
      {rows.map(([c, v], i) => (
        <div key={c} className="grid grid-cols-[26px_130px_1fr_48px] items-center gap-3 text-[13px]">
          <CropIcon crop={crops[c]} size={20} />
          <span className="truncate text-bone/75">{crops[c]?.en}</span>
          <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
            <motion.div className="h-full rounded-full bg-gradient-to-r from-leaf-700 to-leaf" initial={{ width: 0 }} whileInView={{ width: `${Math.max(0, (v - 0.5) / 0.5) * 100}%` }} viewport={{ once: true }} transition={{ delay: i * 0.03, duration: 0.9, ease }} />
          </div>
          <span className="num text-right text-[12px] text-bone/60">{v.toFixed(2)}</span>
        </div>
      ))}
    </div>
  )
}

function PunjabHeat({ mix, crops }) {
  const [hover, setHover] = useState(null)
  const cropCols = ['wheat', 'rice', 'cotton', 'maize', 'sugarcane', 'mustard', 'guar', 'moong', 'barley', 'gram']
  const districts = Object.keys(mix).sort((a, b) => (mix[b].cotton || 0) - (mix[a].cotton || 0))
  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <div className="overflow-x-auto">
        <div className="grid gap-[3px]" style={{ gridTemplateColumns: `150px repeat(${cropCols.length}, 34px)` }}>
          <div />
          {cropCols.map((c) => <div key={c} className="flex h-8 items-center justify-center" title={crops[c]?.en}><CropIcon crop={crops[c]} size={18} /></div>)}
          {districts.map((d) => (
            <div key={d} className="contents">
              <div className="truncate pr-2 text-right text-[11.5px] leading-[26px] text-bone/55">{d}</div>
              {cropCols.map((c) => {
                const v = mix[d][c] || 0
                return <div key={c} onMouseEnter={() => setHover({ d, c, v })} onMouseLeave={() => setHover(null)}
                  className="h-[26px] rounded-[4px] transition-transform hover:scale-110"
                  style={{ background: v === 0 ? 'rgba(255,255,255,.03)' : `rgba(200,241,105,${0.12 + 0.88 * Math.sqrt(v / 0.5)})` }} />
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="min-w-[220px] flex-1 text-[13px] text-bone/60">
        <p className="leading-relaxed">Share of each Punjab district's cropped area, 2012-13 to 2022-23 average — the ground truth the model is scored against: the cotton belt of the south-west, maize and sugarcane in the Doaba foothills, rice–wheat everywhere.</p>
        <div className="mt-5 min-h-[80px] rounded-2xl border border-white/10 p-4">
          {hover ? (<><div className="kicker">{hover.d}</div><div className="mt-1.5 text-bone">{crops[hover.c]?.en}</div><div className="num mt-1 text-[22px] text-leaf">{pct(hover.v, 1)}</div></>) : <div className="text-bone/35">Hover a cell</div>}
        </div>
      </div>
    </div>
  )
}


function Ablation({ rows }) {
  const best = Math.max(...rows.map((r) => r.roc_auc))
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[600px] text-left text-[13px]">
        <thead><tr className="kicker border-b border-white/10 text-[10px]"><th className="py-3 pr-4 font-normal">Features used</th><th className="py-3 pr-4 font-normal">ROC-AUC</th><th className="py-3 pr-4 font-normal">Avg. precision</th><th className="py-3 pr-4 font-normal">Precision @3</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.group} className={`border-b border-white/[0.05] ${r.roc_auc === best ? 'text-leaf' : ''}`}>
              <td className="py-3 pr-4">{r.group} <span className="num text-bone/35">({r.n_features})</span></td>
              <td className="py-3 pr-4"><div className="flex items-center gap-3"><Bar v={r.roc_auc} lo={0.5} on={r.roc_auc === best} /><span className="num">{r.roc_auc.toFixed(3)}</span></div></td>
              <td className="num py-3 pr-4">{r.avg_precision.toFixed(3)}</td>
              <td className="num py-3 pr-4">{pct(r.precision_at_3, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Reliability({ cal }) {
  const W = 320, P = 34
  const x = (v) => P + v * (W - 2 * P), y = (v) => W - P - v * (W - 2 * P)
  return (
    <div className="flex flex-col items-center gap-6">
      <svg viewBox={`0 0 ${W} ${W}`} className="w-full max-w-[340px]">
        {[0, 0.25, 0.5, 0.75, 1].map((g) => (
          <g key={g}><line x1={x(0)} x2={x(1)} y1={y(g)} y2={y(g)} stroke="rgba(255,255,255,.06)" />
            <text x={P - 6} y={y(g) + 3} textAnchor="end" className="num fill-bone/35 text-[9px]">{g}</text>
            <text x={x(g)} y={W - P + 14} textAnchor="middle" className="num fill-bone/35 text-[9px]">{g}</text></g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="rgba(255,255,255,.25)" strokeDasharray="4 4" />
        <motion.polyline fill="none" stroke="#c8f169" strokeWidth="2.5" points={cal.reliability.map((b) => `${x(b.predicted)},${y(b.observed)}`).join(' ')}
          initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }} transition={{ duration: 1.4 }} />
        {cal.reliability.map((b) => <circle key={b.bin} cx={x(b.predicted)} cy={y(b.observed)} r={Math.min(9, 2.5 + Math.sqrt(b.n) / 10)} fill="#c8f169" fillOpacity=".55" />)}
        <text x={W / 2} y={W - 4} textAnchor="middle" className="fill-bone/40 text-[10px]">predicted probability</text>
        <text x={10} y={W / 2} transform={`rotate(-90 10 ${W / 2})`} textAnchor="middle" className="fill-bone/40 text-[10px]">observed frequency</text>
      </svg>
      <div className="grid w-full grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 text-[12.5px]">
        {[[cal.brier.toFixed(3), 'Brier score'], [cal.brier_baseline.toFixed(3), 'Brier, always-the-average guess'], [`${(cal.ece * 100).toFixed(1)}%`, 'Expected calibration error'], [cal.reliability.reduce((s, b) => s + b.n, 0).toLocaleString(), 'held-out predictions']].map(([v, l]) => (
          <div key={l} className="bg-ink-950/80 p-4"><div className="num text-[22px] text-leaf">{v}</div><div className="mt-1 text-bone/50">{l}</div></div>
        ))}
      </div>
    </div>
  )
}

function ShapGlobal({ data }) {
  const rows = data.features.filter((r) => r.feature !== 'crop_code').slice(0, 10)
  const max = rows[0]?.mean_abs_shap || 1
  const LABEL = { win_temp: 'Temperature in crop months', win_tmax: 'Hottest day in crop months', win_tmin: 'Coldest night in crop months', win_rain: 'Rain in crop months', win_rh: 'Humidity in crop months', win_solar: 'Sunlight in crop months', win_months: 'Months in field', ann_temp: 'Annual temperature', ann_rain: 'Annual rain', monsoon_share: 'Monsoon share of rain', coldest: 'Coldest month', hottest: 'Hottest month', phh2o: 'Soil pH', soc: 'Soil organic carbon', nitrogen: 'Soil nitrogen', clay: 'Clay', sand: 'Sand', silt: 'Silt', cec: 'Soil CEC', bdod: 'Bulk density', irrigation: 'Irrigation share' }
  return (
    <div className="space-y-2.5">
      {rows.map((r, i) => (
        <div key={r.feature} className="grid grid-cols-[200px_1fr_56px] items-center gap-4 text-[13px]">
          <span className="truncate text-bone/70">{LABEL[r.feature] || r.feature}</span>
          <div className="h-2.5 overflow-hidden rounded-full bg-white/[0.06]">
            <motion.div className="h-full rounded-full bg-gradient-to-r from-leaf-700 to-leaf" initial={{ width: 0 }} whileInView={{ width: `${(r.mean_abs_shap / max) * 100}%` }} viewport={{ once: true }} transition={{ delay: i * 0.05, duration: 0.9 }} />
          </div>
          <span className="num text-right text-[12px] text-bone/55">{r.mean_abs_shap.toFixed(3)}</span>
        </div>
      ))}
      <p className="pt-2 text-[11.5px] text-bone/40">{data.method}; additivity check max error {data.additivity_max_error.toExponential(1)}. Crop identity (the base rate of each crop) is excluded from the chart. shap's TreeExplainer was rejected because it failed the additivity check on this model's categorical splits.</p>
    </div>
  )
}

function ForecastModel({ f }) {
  const ly = f.leave_years_out
  const crops = Object.entries(ly.per_crop || {}).sort((a, b) => b[1].skill_vs_normal_year - a[1].skill_vs_normal_year)
  const curve = f.learned?.wheat_late_season_temp || []
  const hot = f.learned?.wheat_late_hot_days || []
  const max = Math.max(1, ...curve.map((c) => Math.abs(c.yield_change_pct)), ...hot.map((c) => Math.abs(c.yield_change_pct)))
  return (
    <Block kicker="Model 3 · seasonal forecast" title="Can this season's weather move the yield?"
      note={`A second model learns year-to-year yield swings (log yield minus each district's trend) from that season's weather: temperature, rain, sunshine, hot days ≥35 °C and frost nights in the crop's own months. ${f.data.rows.toLocaleString('en-IN')} district-crop-years, ${f.data.districts} districts, ${f.data.years}. The ECMWF 6-month forecast is fed into it; each crop's effect is scaled by how well it predicted years it never saw.`}>
      <div className="grid gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 text-[12.5px] md:grid-cols-4">
        {[[`${(ly.model.skill_vs_normal_year * 100).toFixed(1)}%`, 'skill vs "normal year", whole years held out'],
          [ly.model.corr.toFixed(2), 'correlation with real yield swings, unseen years'],
          [`${(f.leave_districts_out.model.skill_vs_normal_year * 100).toFixed(1)}%`, 'skill with districts held out'],
          [`${(ly.punjab.skill_vs_normal_year * 100).toFixed(1)}%`, 'skill in Punjab districts (irrigation hides weather)']].map(([v, l]) => (
          <div key={l} className="bg-ink-950/80 p-5"><div className="num text-[26px] text-leaf">{v}</div><div className="mt-1 leading-snug text-bone/50">{l}</div></div>
        ))}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <div className="kicker mb-2">Per crop · unseen years · calibration used</div>
          <div className="space-y-1.5">
            {crops.map(([c, s]) => (
              <div key={c} className="grid grid-cols-[90px_1fr_70px_60px] items-center gap-3 text-[12px]">
                <span className="capitalize text-bone/70">{c}</span>
                <div className="h-1.5 rounded-full bg-white/[0.06]"><div className="h-full rounded-full bg-leaf" style={{ width: `${Math.max(1, s.skill_vs_normal_year * 100 * 8)}%` }} /></div>
                <span className="num text-right text-bone/60">{(s.skill_vs_normal_year * 100).toFixed(1)}%</span>
                <span className="num text-right text-bone/40">×{(f.calibration?.[c] ?? 0).toFixed(2)}</span>
              </div>
            ))}
          </div>
        </div>
        <div>
          <div className="kicker mb-2">What it learned · wheat, last two months of the season</div>
          {[['°C warmer than normal', curve, 'value'], ['extra days ≥35 °C', hot, 'value']].map(([lab, rows]) => (
            <div key={lab} className="mb-4">
              <div className="mb-1 text-[11px] text-bone/45">{lab}</div>
              <div className="flex items-end gap-1.5">
                {rows.map((r) => (
                  <div key={r.value} className="flex flex-1 flex-col items-center">
                    <div className="relative flex h-16 w-full items-center justify-center">
                      <div className={`absolute w-3 rounded ${r.yield_change_pct >= 0 ? 'bottom-1/2 bg-leaf' : 'top-1/2 bg-ember'}`} style={{ height: `${(Math.abs(r.yield_change_pct) / max) * 50}%` }} />
                    </div>
                    <div className="num text-[10px] text-bone/60">{r.yield_change_pct > 0 ? '+' : ''}{r.yield_change_pct.toFixed(1)}%</div>
                    <div className="num text-[10px] text-bone/35">{r.value > 0 ? '+' : ''}{r.value}</div>
                  </div>
                ))}
              </div>
            </div>
          ))}
          <p className="text-[11px] leading-relaxed text-bone/40">Direction matches agronomy (heat at grain filling cuts wheat yield). Effects are small because district averages and irrigation smooth out weather.</p>
        </div>
      </div>
    </Block>
  )
}

export default function Lab() {
  const [m, setM] = useState(null)
  useEffect(() => { getModel().then(setM) }, [])
  const sel = m?.classification.find((r) => r.id === m.selected.clf)
  const selY = m?.yield.find((r) => r.id === m.selected.reg)
  const nat = m?.classification.find((r) => r.id === 'national')
  return (
    <div className="relative min-h-screen bg-ink-950">
      <div className="pointer-events-none fixed inset-0" style={{ background: 'radial-gradient(60% 50% at 80% 0%, rgba(200,241,105,.08), transparent), radial-gradient(50% 40% at 0% 30%, rgba(125,211,252,.06), transparent)' }} />
      <TopBar />
      <div className="relative mx-auto max-w-[1180px] space-y-6 px-5 pb-24 pt-28 md:px-8">
        <Reveal>
          <div className="kicker">Model lab · trained on Government of India statistics</div>
          <h1 className="display mt-4 text-[clamp(56px,8vw,120px)]">An honest <span className="italic text-leaf">baseline.</span></h1>
          <p className="mt-5 max-w-[66ch] text-[15.5px] leading-relaxed text-bone/60">
            AgriSense learns from what Indian farmers actually grow: {m ? m.data.districts : '700+'} districts of official Area-Production-Yield
            statistics, joined with 30-year NASA climate and global soil maps. Every score below is measured on districts the model never saw
            during training, next to simple baselines it has to beat.
          </p>
        </Reveal>

        {m && (
          <>
            <Reveal delay={0.1} className="grid grid-cols-2 gap-px overflow-hidden rounded-3xl border border-white/10 bg-white/10 md:grid-cols-4">
              {[[m.data.districts, `districts · ${m.data.states} states`], [m.data.crops, 'crops incl. wheat, paddy, cotton, sugarcane'],
                [pct(sel.precision_at_3), `precision@3 on unseen districts (national baseline ${pct(nat.precision_at_3)})`],
                [pct(selY.mape, 0), 'median yield error on unseen districts']].map(([v, l]) => (
                <div key={l} className="bg-ink-950/80 px-6 py-6"><div className="num text-[34px] text-leaf">{v}</div><div className="mt-1 text-[12.5px] leading-snug text-bone/50">{l}</div></div>
              ))}
            </Reveal>

            <Block kicker="System" title="From a polygon to a planting plan" note="Every input is fetched live for the exact plot from the same sources the model was trained on, so there is no gap between training data and what the app sees.">
              <Pipeline />
            </Block>

            <Block kicker="Task 1 · which crops belong here" title="Does it beat the obvious?"
              note={`Label: a crop is "established" in a district if it covers ≥${m.data.threshold * 100}% of gross cropped area (${m.data.years}). 5-fold cross-validation grouped by district. Precision@3: of the three crops ranked highest for a held-out district, how many it really grows. The same-state baseline is strong — it already knows what the neighbours grow — so the honest question is what climate and soil add on top.`}>
              <ClfBoard rows={m.classification} selected={m.selected.clf} />
            </Block>

            <Block kicker="Task 2 · how much it yields" title="Yield on unseen districts" note={`Target: median yield (t/ha) in the years the crop was grown, as paddy and seed-cotton equivalents; ${m.data.yield_rows.toLocaleString()} district–crop pairs. The app's 80% yield range comes from these out-of-district errors.${(m.yield.find((r) => r.id === 'y_state')?.mape ?? 1) <= selY.mape ? ' Honest result: the yield model ties — but does not beat — simply taking the same-state median. We still serve it because it responds to your field\'s own irrigation and climate, which a fixed median cannot.' : ''}`}>
              <YieldBoard rows={m.yield} selected={m.selected.reg} />
            </Block>

            {m.experiments && (
              <>
                <Block kicker="Experiment 1 · ablation" title="What carries the signal?" note="Same model and grouped cross-validation, trained on one feature group at a time. Climate alone does almost all the work; the 1 km soil maps and irrigation share add little on top — an honest finding about the data, not a tuning failure.">
                  <Ablation rows={m.experiments.ablation} />
                </Block>
                <div className="grid gap-6 lg:grid-cols-2">
                  <Block kicker="Experiment 2 · calibration" title="Can the percentages be trusted?" note="Held-out predictions grouped into ten bins. On the dashed line, a predicted 70% comes true 70% of the time.">
                    <Reliability cal={m.experiments.calibration} />
                  </Block>
                  <Block kicker="Experiment 3 · time" title="Does it hold up over time?" note={m.experiments.time_transfer.note}>
                    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 text-[12.5px]">
                      {[[m.experiments.time_transfer.model_auc_on_late.toFixed(3), `ROC-AUC on ${m.experiments.time_transfer.test_period} practice, trained on ${m.experiments.time_transfer.train_period}, unseen districts`],
                        [pct(m.experiments.time_transfer.label_change_rate, 1), 'of district–crop labels changed between the two periods']].map(([v, l]) => (
                        <div key={l} className="bg-ink-950/80 p-5"><div className="num text-[28px] text-leaf">{v}</div><div className="mt-1 leading-snug text-bone/50">{l}</div></div>
                      ))}
                    </div>
                  </Block>
                </div>
                <Block kicker="Experiment 4 · explainability" title="What the model listens to (SHAP)">
                  <ShapGlobal data={m.experiments.shap_global} />
                </Block>
              </>
            )}

            {m.forecast_model && <ForecastModel f={m.forecast_model} />}

            <Block kicker="Per crop" title="Where it is sure — and where not" note="ROC-AUC per crop on held-out districts (0.5 = coin flip, 1.0 = perfect).">
              <PerCrop auc={m.per_crop_auc} crops={m.crops} />
            </Block>

            <Block kicker="Ground truth" title="What Punjab actually sows">
              <PunjabHeat mix={m.punjab_mix} crops={m.crops} />
            </Block>

            <Block kicker="Limits" title="What this model is not">
              <ul className="grid gap-3 text-[13.5px] leading-relaxed text-bone/65 md:grid-cols-2">
                {[
                  'It learns district-level practice, not single-field trials. Two farms in one district differ in ways statistics cannot see.',
                  '"Established" mirrors what farmers grow today — including Punjab\'s water-hungry paddy. The Save-water goal exists to counter that bias.',
                  'Soil comes from 1 km global maps. Fertiliser doses must come from your Soil Health Card, not this app.',
                  'Profit uses MSP and an all-India cost of production; mandi prices and your own costs will differ.',
                  'Horticulture (potato, vegetables, kinnow) is outside the field-crop statistics used, so it is not ranked.',
                  'Decision support only — confirm with your Krishi Vigyan Kendra or a PAU expert.',
                ].map((s) => <li key={s} className="rounded-2xl border border-white/[0.07] p-4">{s}</li>)}
              </ul>
            </Block>

            <Block kicker="Data & credits" title="Sources">
              <div className="grid gap-3 text-[13px] md:grid-cols-2">
                {[
                  [Database, 'Crop statistics', 'Directorate of Economics & Statistics, Govt. of India — district Area-Production-Yield, 1997-2023 (India Data Portal, ODC-BY).'],
                  [CloudSun, 'Climate', 'NASA POWER agro-climatology (30-yr monthly normals); Open-Meteo ERA5 for ET₀ and the 7-day forecast.'],
                  [Layers, 'Soil', 'ISRIC SoilGrids 2.0, 1 km aggregated, 0–30 cm (CC-BY 4.0).'],
                  [Droplets, 'Irrigation', 'ICRISAT district-level panel: gross irrigated / gross cropped area (Mendeley Data).'],
                  [BookOpen, 'Agronomy', 'PAU Package of Practices — Rabi 2025-26 & Kharif 2026: sowing windows and 12 intercropping systems, with page references.'],
                  [Coins, 'Prices', 'Cabinet MSP decisions: Kharif 2026-27 and Rabi 2027-28; sugarcane FRP 2026-27.'],
                  [Sprout, 'Water method', 'FAO Irrigation & Drainage Paper 56 crop coefficients; USDA-SCS effective rainfall.'],
                  [Layers, 'Soil Health Card', 'Ministry of Agriculture & FW — village-wise lab results 2023-25 (196k Punjab samples, 1,453 villages), via India Data Portal (ODC-BY). Shown as "soil tests near you"; not a model input.'],
                  [Satellite, 'Imagery', 'Copernicus Sentinel-2 L2A via Earth Search (Element 84); Esri World Imagery basemap.'],
                ].map(([I, t, d]) => (
                  <div key={t} className="flex gap-3 rounded-2xl border border-white/[0.07] p-4">
                    <I size={16} className="mt-0.5 shrink-0 text-leaf" />
                    <div><div className="font-medium">{t}</div><div className="mt-1 text-bone/55">{d}</div></div>
                  </div>
                ))}
              </div>
            </Block>

            <Reveal className="flex flex-col items-center gap-5 py-10 text-center">
              <h2 className="display text-[48px]">See it on a real field.</h2>
              <Link to="/" className="btn-primary text-[15px]">Open field studio <ArrowRight size={16} /></Link>
            </Reveal>
          </>
        )}
      </div>
    </div>
  )
}
