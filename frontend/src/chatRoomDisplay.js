export function counterpartDisplayName(room) {
  if (!room.counterpart_claimed) return room.counterpart_name || "";
  if (room.counterpart_name && room.counterpart_nickname) {
    return `${room.counterpart_name} (${room.counterpart_nickname})`;
  }
  return room.counterpart_name || room.counterpart_nickname || "";
}

export function showParticipantNameNotice(room) {
  return room?.relationship_label === "나를 챙겨주는 마니또" || room?.results_released === true;
}
