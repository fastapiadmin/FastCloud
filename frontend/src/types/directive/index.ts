import type { Directive } from "vue";
import type { RippleDirective } from "@/directives";

declare module "vue" {
  export interface GlobalDirectives {
    vHasPerm: Directive;
    vRipple: RippleDirective;
  }
}
