import { isMainModule } from '../desk-check/lib/common.mjs';
import { main } from './registry-format.mjs';
if (isMainModule(import.meta)) main();
