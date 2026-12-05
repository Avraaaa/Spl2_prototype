/** Board model now lives in @datasoft/shared-api (used by web and mobile). */
export type { BoardCard, BoardStage, StageGroup, MoveAction } from '@datasoft/shared-api';
export {
  groupByStatusAndStage,
  canDropOnStatus,
  allowedStatusTargets,
  dropReason,
  moveAction,
} from '@datasoft/shared-api';
