import { useState } from 'react';
import { dataToPath, scaleLinear } from '../helpers';

export type Series = { label: string; color: string; values: number[]; colors?: string[] };
type ChartProps = { title: string; labels: string[]; series: Series[]; kind?: 'line' | 'area' | 'stackedArea' | 'bar' | 'stackedBar' | 'scatter'; height?: number };

export function Chart({ title, labels, series, kind = 'line', height = 190 }: ChartProps) {
  const [activeValue, setActiveValue] = useState('');
  const width = 640;
  const pad = { left: 42, right: 14, top: 18, bottom: 38 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxValue = kind === 'stackedArea' || kind === 'stackedBar'
    ? Math.max(1, ...labels.map((_, index) => series.reduce((sum, item) => sum + (item.values[index] ?? 0), 0)))
    : Math.max(1, ...series.flatMap((item) => item.values));
  const y = scaleLinear([0, maxValue], [pad.top + plotH, pad.top]);
  const isBar = kind === 'bar' || kind === 'stackedBar';
  const slot = plotW / Math.max(labels.length, 1);
  const x = (index: number) => {
    if (isBar) return pad.left + (index + 0.5) * slot;
    return pad.left + (labels.length <= 1 ? plotW / 2 : (index / (labels.length - 1)) * plotW);
  };
  const pointInteraction = (value: string) => ({
    tabIndex: -1,
    'data-chart-point': true,
    'aria-label': value,
    onFocus: () => setActiveValue(value),
    onBlur: () => setActiveValue(''),
    onMouseEnter: () => setActiveValue(value),
    onMouseLeave: () => setActiveValue(''),
  });
  const grid = [0, 0.25, 0.5, 0.75, 1];
  return (
    <figure className="analytics-chart">
      <figcaption><h3>{title}</h3><div className="analytics-legend">{series.map((item) => <span key={item.label}><i style={{ backgroundColor: item.color }} />{item.label}</span>)}</div></figcaption>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-label={`${title}. Use the arrow keys to inspect chart values.`}
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
          const marks = Array.from(event.currentTarget.querySelectorAll<SVGElement>('[data-chart-point]'));
          if (!marks.length) return;
          event.preventDefault();
          const index = marks.findIndex((mark) => mark === event.target);
          const direction = event.key === 'ArrowRight' ? 1 : -1;
          const next = index < 0 ? (direction === 1 ? 0 : marks.length - 1) : (index + direction + marks.length) % marks.length;
          marks[next]?.focus();
        }}
      >
        {grid.map((fraction) => {
          const gy = pad.top + fraction * plotH;
          return <g key={fraction}><line x1={pad.left} x2={width - pad.right} y1={gy} y2={gy} className="chart-grid" /><text x={pad.left - 7} y={gy + 4} textAnchor="end" className="chart-axis">{Math.round(maxValue * (1 - fraction))}</text></g>;
        })}
        {isBar ? series.map((item, sIndex) => item.values.map((value, index) => {
          const barWidth = kind === 'stackedBar' ? slot * .58 : slot * .72 / series.length;
          const stackBase = kind === 'stackedBar' ? series.slice(0, sIndex).reduce((sum, before) => sum + (before.values[index] ?? 0), 0) : 0;
          const xx = kind === 'stackedBar' ? x(index) - barWidth / 2 : x(index) + barWidth * (sIndex - series.length / 2);
          const yy = y(stackBase + value);
          return <rect key={`${item.label}-${index}`} x={xx} y={yy} width={barWidth} height={Math.max(0, y(stackBase) - yy)} fill={item.colors?.[index] ?? item.color} {...pointInteraction(`${labels[index]} · ${item.label}: ${value}`)} />;
        })) : series.map((item, seriesIndex) => {
          const base = kind === 'stackedArea' ? labels.map((_, index) => series.slice(0, seriesIndex).reduce((sum, previous) => sum + (previous.values[index] ?? 0), 0)) : labels.map(() => 0);
          const pts = item.values.map((value, index) => ({ x: x(index), y: y((base[index] ?? 0) + value) }));
          const path = dataToPath(pts);
          const lower = base.map((value, index) => `L${x(index)},${y(value)}`).reverse().join(' ');
          const area = `${path} ${lower} Z`;
          return (
            <g key={item.label}>
              {(kind === 'area' || kind === 'stackedArea') && <path d={area} fill={item.color} opacity=".16" />}
              {kind !== 'scatter' && <path d={path} fill="none" stroke={item.color} strokeWidth="2.5" />}
              {pts.map((point, index) => (
                <circle
                  key={index}
                  cx={point.x}
                  cy={point.y}
                  r={kind === 'scatter' ? 4 : 3}
                  fill={item.color}
                  {...pointInteraction(`${labels[index]} · ${item.label}: ${item.values[index]}`)}
                />
              ))}
            </g>
          );
        })}
        {labels.map((label, index) => labels.length < 13 || index % Math.ceil(labels.length / 12) === 0 ? <text key={`${label}-${index}`} x={x(index)} y={height - 10} textAnchor="middle" className="chart-axis">{/^\d{4}-\d{2}-\d{2}$/.test(label) ? label.slice(5) : label}</text> : null)}
      </svg>
      <output className="analytics-chart-value">{activeValue}</output>
      <table className="visually-hidden"><caption>{title} data</caption><thead><tr><th>Period</th>{series.map((item) => <th key={item.label}>{item.label}</th>)}</tr></thead><tbody>{labels.map((label, index) => <tr key={label}><th>{label}</th>{series.map((item) => <td key={item.label}>{item.values[index] ?? 0}</td>)}</tr>)}</tbody></table>
    </figure>
  );
}
