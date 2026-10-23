import NetInfo, { type NetInfoState } from '@react-native-community/netinfo';

/**
 * Connectivity adapter (ADR-0011).
 *
 * ADVISORY ONLY. NetInfo reports what the OS believes about the radio, which is
 * not the same as whether the API is reachable: a phone can show "connected" on
 * a captive-portal Wi-Fi that drops every request, and can show "offline" on a
 * flaky link that still completes a retry. Sync correctness therefore never
 * depends on this signal — the sync engine classifies real HTTP outcomes. This
 * adapter exists purely to show the surveyor a hint and to opportunistically
 * nudge a sync attempt; a wrong hint can only delay or prompt a retry, never
 * drop or duplicate field data.
 */

export interface ConnectivityHint {
  /** The OS's belief, which may be wrong. Never used to gate a write. */
  readonly likelyOnline: boolean;
  readonly transport: string;
  /** True when the OS says the link is metered; shown so large syncs can wait. */
  readonly expensive: boolean;
}

function toHint(state: NetInfoState): ConnectivityHint {
  const reachable = state.isInternetReachable;
  const connected = state.isConnected === true;
  return {
    // Treat "unknown reachability but connected" as likely online: the sync
    // engine will find out for certain by trying.
    likelyOnline: connected && reachable !== false,
    transport: state.type,
    expensive: state.details?.isConnectionExpensive === true,
  };
}

export const connectivity = {
  async currentHint(): Promise<ConnectivityHint> {
    return toHint(await NetInfo.fetch());
  },

  /**
   * Subscribe to advisory changes. Returns an unsubscribe function. A caller
   * may use this to opportunistically trigger a sync attempt, but must still
   * treat the attempt's real result as the only source of truth.
   */
  subscribe(onChange: (hint: ConnectivityHint) => void): () => void {
    return NetInfo.addEventListener((state) => onChange(toHint(state)));
  },
};
