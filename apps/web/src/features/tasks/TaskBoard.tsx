import { useState } from 'react';
import type { ReactNode } from 'react';
import type { Task, TaskStatus } from './taskBoard.helpers';
import { filterTasks, groupTasks, shouldMoveTask, taskStatuses } from './taskBoard.helpers';
import { TaskCard } from './TaskCard';

const labels: Record<TaskStatus, string> = {
  todo: 'To do',
  in_progress: 'In progress',
  done: 'Done',
};

type TaskBoardProps = {
  tasks: Task[];
  userId: number;
  assignees: { id: number; full_name: string }[];
  onMove: (id: number, status: TaskStatus) => void;
  onEdit: (task: Task) => void;
  notes: (id: number) => ReactNode;
  editor: (task: Task) => ReactNode;
};

export function TaskBoard({ tasks, userId, assignees, onMove, onEdit, notes, editor }: TaskBoardProps) {
  const [mineOnly, setMineOnly] = useState(false);
  const [assignee, setAssignee] = useState('');
  const [search, setSearch] = useState('');
  const [dragged, setDragged] = useState<Task | null>(null);
  const [hoveredStatus, setHoveredStatus] = useState<TaskStatus | null>(null);
  const visible = filterTasks(tasks, { mineId: userId, mineOnly, assignee, search });
  const groups = groupTasks(visible);

  return <section className="task-board-wrap" aria-label="Internal task board">
    <div className="task-filters">
      <label>Tasks<select value={mineOnly ? 'mine' : 'all'} onChange={event => setMineOnly(event.target.value === 'mine')}>
        <option value="all">All tasks</option><option value="mine">My tasks</option>
      </select></label>
      <label>Assignee<select value={assignee} onChange={event => setAssignee(event.target.value)}>
        <option value="">All assignees</option>
        {assignees.map(person => <option key={person.id} value={person.id}>{person.full_name}</option>)}
      </select></label>
      <label>Search tasks<input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Title or request reference" /></label>
    </div>
    <div className="task-board">
      {taskStatuses.map(status => <section
        className={`task-column${hoveredStatus === status ? ' is-drop-target' : ''}`}
        key={status}
        aria-label={`${labels[status]} tasks`}
        onDragOver={event => event.preventDefault()}
        onDragEnter={event => { event.preventDefault(); setHoveredStatus(status); }}
        onDragLeave={event => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setHoveredStatus(null);
        }}
        onDrop={event => {
          event.preventDefault();
          if (dragged && shouldMoveTask(dragged.status, status)) onMove(dragged.id, status);
          setDragged(null);
          setHoveredStatus(null);
        }}
      >
        <header><h2>{labels[status]}</h2><span className="task-count" aria-label={`${groups[status].length} tasks`}>{groups[status].length}</span></header>
        <div className="task-column-body">
          {groups[status].map(task => <div className="task-board-item" key={task.id}>
            <button
              className="task-drag-handle"
              type="button"
              draggable
              aria-label={`Drag ${task.title}`}
              title="Drag task to another column"
              onDragStart={event => {
                event.dataTransfer.setData('text/plain', String(task.id));
                event.dataTransfer.effectAllowed = 'move';
                setDragged(task);
              }}
              onDragEnd={() => { setDragged(null); setHoveredStatus(null); }}
            >⠿</button>
            <TaskCard task={task} onMove={onMove} onEdit={() => onEdit(task)} notes={notes(task.id)} editor={editor(task)} dragging={dragged?.id === task.id} />
          </div>)}
          {groups[status].length === 0 && <p className="task-column-empty">Drop a task here</p>}
        </div>
      </section>)}
    </div>
  </section>;
}
