/**
 * React Native entry point.
 *
 * ONE shared app for Android and iOS (ADR-0001). Android is the PR1 hands-on
 * validation platform; iOS parity is maintained in code and configuration
 * (ADR-0011).
 *
 * @format
 */

import { AppRegistry } from 'react-native';

import { name as appName } from './app.json';
import App from './src/App';

AppRegistry.registerComponent(appName, () => App);
