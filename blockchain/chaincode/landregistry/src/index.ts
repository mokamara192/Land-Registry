/**
 * SL-DLRBVP PR1 landregistry chaincode entry point.
 *
 * Runs as chaincode-as-a-service (ADR-0015): `fabric-chaincode-node server`
 * loads `contracts` from this module and serves the peers that dial in.
 * PROTOTYPE ONLY. Synthetic data. No legal effect.
 */
import { LandRegistryContract } from './landRegistryContract';

export { LandRegistryContract } from './landRegistryContract';
export const contracts: (typeof LandRegistryContract)[] = [LandRegistryContract];
