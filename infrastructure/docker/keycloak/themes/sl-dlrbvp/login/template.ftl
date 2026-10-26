<#--
  SL-DLRBVP prototype login shell. Based on keycloak.v2/login/template.ftl (Keycloak 26.8.0).

  Only the page chrome around the card changes: a prototype banner, the SL-DLRBVP brand
  bar, an explanatory panel and a legal footer. The <head> (scripts, session polling,
  password visibility) and everything inside the card (<#nested> sections, alerts,
  "try another way", organisation switch) are kept as in the parent theme, so every
  Keycloak page that uses registrationLayout keeps working.

  Test harnesses read the FIRST action="..." on the login page as the credential form, so
  no form may be placed ahead of the card's content.

  PROTOTYPE: never use the name, emblem or branding of any real authority (AGENTS.md §2.4).
-->
<#import "field.ftl" as field>
<#import "footer.ftl" as loginFooter>
<#import "theme-resources.ftl" as themeResourceTags>
<#macro username>
  <#assign label>
    <#if !realm.loginWithEmailAllowed>${msg("username")}<#elseif !realm.registrationEmailAsUsername>${msg("usernameOrEmail")}<#else>${msg("email")}</#if>
  </#assign>
  <@field.group name="username" label=label>
    <div class="${properties.kcInputGroup}">
      <div class="${properties.kcInputGroupItemClass} ${properties.kcFill}">
        <span class="${properties.kcInputClass} ${properties.kcFormReadOnlyClass}">
          <input id="kc-attempted-username" value="${auth.attemptedUsername}" readonly>
        </span>
      </div>
      <div class="${properties.kcInputGroupItemClass}">
        <button id="reset-login" class="${properties.kcFormPasswordVisibilityButtonClass} kc-login-tooltip" type="button"
              aria-label="${msg('restartLoginTooltip')}" onclick="location.href='${url.loginRestartFlowUrl}'">
            <i class="fa-sync-alt fas" aria-hidden="true"></i>
            <span class="kc-tooltip-text">${msg("restartLoginTooltip")}</span>
        </button>
      </div>
    </div>
  </@field.group>
</#macro>

<#macro registrationLayout bodyClass="" displayInfo=false displayMessage=true displayRequiredFields=false>
<#assign slClientId = (client.clientId)!''>
<#assign slClientBaseUrl = (client.baseUrl)!''>
<#assign slIsPortal = slClientId == "sl-dlrbvp-web">
<!DOCTYPE html>
<html class="${properties.kcHtmlClass!}" lang="${lang}"<#if realm.internationalizationEnabled> dir="${(locale.rtl)?then('rtl','ltr')}"</#if>>

<head>
    <meta charset="utf-8">
    <meta http-equiv="Content-Type" content="text/html; charset=UTF-8" />
    <meta name="color-scheme" content="light${darkMode?then(' dark', '')}">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex, nofollow">

    <#if properties.meta?has_content>
        <#list properties.meta?split(' ') as meta>
            <meta name="${meta?split('==')[0]}" content="${meta?split('==')[1]}"/>
        </#list>
    </#if>
    <title>${msg("loginTitle", (realm.displayName!''))}</title>
    <link rel="icon" type="image/svg+xml" href="${url.resourcesPath}/img/brand-mark.svg" />
    <#if themeResources?? && themeResources.stylesCommon?has_content>
        <@themeResourceTags.renderStyles themeResources.stylesCommon url.resourcesCommonPath />
    <#elseif properties.stylesCommon?has_content>
        <#list properties.stylesCommon?split(' ') as style>
            <link href="${url.resourcesCommonPath}/${style}" rel="stylesheet" />
        </#list>
    </#if>
    <#if themeResources?? && themeResources.styles?has_content>
        <@themeResourceTags.renderStyles themeResources.styles url.resourcesPath />
    <#elseif properties.styles?has_content>
        <#list properties.styles?split(' ') as style>
            <link href="${url.resourcesPath}/${style}" rel="stylesheet" />
        </#list>
    </#if>
    <script type="importmap">
        {
            "imports": {
                "rfc4648": "${url.resourcesCommonPath}/vendor/rfc4648/rfc4648.js"
            }
        }
    </script>
    <#if darkMode>
      <script type="module" async blocking="render">
          <#outputformat "JavaScript">
          const DARK_MODE_CLASS = ${properties.kcDarkModeClass?c};
          const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");

          updateDarkMode(mediaQuery.matches);
          mediaQuery.addEventListener("change", (event) => updateDarkMode(event.matches));

          function updateDarkMode(isEnabled) {
            const { classList } = document.documentElement;

            if (isEnabled) {
              classList.add(DARK_MODE_CLASS);
            } else {
              classList.remove(DARK_MODE_CLASS);
            }
          }
          </#outputformat>
      </script>
    </#if>
    <#if themeResources?? && themeResources.scripts?has_content>
        <@themeResourceTags.renderScripts themeResources.scripts url.resourcesPath "text/javascript" />
    <#elseif properties.scripts?has_content>
        <#list properties.scripts?split(' ') as script>
            <script src="${url.resourcesPath}/${script}" type="text/javascript"></script>
        </#list>
    </#if>
    <#if scripts??>
        <#list scripts as script>
            <script src="${script}" type="text/javascript"></script>
        </#list>
    </#if>
    <script type="module" src="${url.resourcesPath}/js/passwordVisibility.js"></script>
    <script type="module">
        <#outputformat "JavaScript">
        import { startSessionPolling } from ${(url.resourcesPath + "/js/authChecker.js")?c};

        startSessionPolling(
            ${url.ssoLoginInOtherTabsUrl?c}
        );
        </#outputformat>
    </script>
    <script type="module">
        document.addEventListener("click", (event) => {
            const link = event.target.closest("a[data-once-link]");

            if (!link) {
                return;
            }

            if (link.getAttribute("aria-disabled") === "true") {
                event.preventDefault();
                return;
            }

            const { disabledClass } = link.dataset;

            if (disabledClass) {
                link.classList.add(...disabledClass.trim().split(/\s+/));
            }

            link.setAttribute("role", "link");
            link.setAttribute("aria-disabled", "true");
        });
    </script>
    <#if authenticationSession??>
        <script type="module">
             <#outputformat "JavaScript">
            import { checkAuthSession } from ${(url.resourcesPath + "/js/authChecker.js")?c};

            checkAuthSession(
                ${authenticationSession.authSessionIdHash?c}
            );
            </#outputformat>
        </script>
    </#if>
    <script>
      // Workaround for https://bugzilla.mozilla.org/show_bug.cgi?id=1404468
      const isFirefox = true;
    </script>
</head>

<body id="keycloak-bg" class="${properties.kcBodyClass!} sl-body" data-page-id="login-${pageId}">
<a class="sl-skip" href="#kc-page-title">${msg("slSkipToForm")}</a>

<div class="sl-banner" role="note">
  <strong>${msg("slPrototypeBanner")}</strong>
  <span>${msg("slSyntheticOnly")}</span>
</div>

<header class="sl-topbar">
  <div class="sl-topbar__inner">
    <span class="sl-brand">
      <img class="sl-brand__mark" src="${url.resourcesPath}/img/brand-mark.svg" alt="" aria-hidden="true" width="40" height="40">
      <span class="sl-brand__text">
        <span class="sl-brand__name">SL-DLRBVP</span>
        <span class="sl-brand__subtitle">${msg("slBrandSubtitle")}</span>
      </span>
    </span>
    <#if slClientBaseUrl?has_content>
      <a class="sl-topbar__back" href="${slClientBaseUrl}">${msg("slBackToPortal")}</a>
    </#if>
  </div>
</header>

<div class="sl-shell">
  <div class="sl-layout">
    <#-- The card comes first in the document so it holds the page's h1 before the panel's
         h2; CSS places the panel on its left on wide screens. -->
    <main class="${properties.kcLoginMain!} sl-card">
      <div class="${properties.kcLoginMainHeader!} sl-card__header">
        <p class="sl-card__eyebrow">${msg(slIsPortal?then("slSignInEyebrowStaff", "slSignInEyebrow"))}</p>
        <h1 class="${properties.kcLoginMainTitle!} sl-card__title" id="kc-page-title"><#nested "header"></h1>
        <#if pageId == "login.ftl" || pageId == "login">
          <p class="sl-card__subtitle">${msg(slIsPortal?then("slSignInSubtitleStaff", "slSignInSubtitle"))}</p>
        </#if>
        <#if realm.internationalizationEnabled  && locale.supported?size gt 1>
        <div class="${properties.kcLoginMainHeaderUtilities!}">
          <div class="${properties.kcInputClass!}">
            <select
              aria-label="${msg("languages")}"
              id="login-select-toggle"
              onchange="if (this.value) window.location.href=this.value"
            >
              <#list locale.supported?sort_by("label") as l>
                <option
                  value="${l.url}"
                  ${(l.languageTag == locale.currentLanguageTag)?then('selected','')}
                >
                  ${l.label}
                </option>
              </#list>
            </select>
            <span class="${properties.kcFormControlUtilClass}">
              <span class="${properties.kcFormControlToggleIcon!}">
                <svg
                  class="pf-v5-svg"
                  viewBox="0 0 320 512"
                  fill="currentColor"
                  aria-hidden="true"
                  role="img"
                  width="1em"
                  height="1em"
                >
                  <path
                    d="M31.3 192h257.3c17.8 0 26.7 21.5 14.1 34.1L174.1 354.8c-7.8 7.8-20.5 7.8-28.3 0L17.2 226.1C4.6 213.5 13.5 192 31.3 192z"
                  >
                  </path>
                </svg>
              </span>
            </span>
          </div>
        </div>
        </#if>
      </div>
      <div class="${properties.kcLoginMainBody!}">
        <#if !(auth?has_content && auth.showUsername() && !auth.showResetCredentials())>
            <#if displayRequiredFields>
                <div class="${properties.kcContentWrapperClass!}">
                    <div class="${properties.kcLabelWrapperClass!} subtitle">
                        <span class="${properties.kcInputHelperTextItemTextClass!}">
                          <span class="${properties.kcInputRequiredClass!}">*</span> ${msg("requiredFields")}
                        </span>
                    </div>
                </div>
            </#if>
        <#else>
            <#if displayRequiredFields>
                <div class="${properties.kcContentWrapperClass!}">
                    <div class="${properties.kcLabelWrapperClass!} subtitle">
                        <span class="${properties.kcInputHelperTextItemTextClass!}">
                          <span class="${properties.kcInputRequiredClass!}">*</span> ${msg("requiredFields")}
                        </span>
                    </div>
                    <div class="${properties.kcFormClass} ${properties.kcContentWrapperClass}">
                        <#nested "show-username">
                        <@username />
                    </div>
                </div>
            <#else>
                <div class="${properties.kcFormClass} ${properties.kcContentWrapperClass}">
                  <#nested "show-username">
                  <@username />
                </div>
            </#if>
        </#if>

        <#-- App-initiated actions should not see warning messages about the need to complete the action -->
        <#-- during login.                                                                               -->
        <#if displayMessage && message?has_content && (message.type != 'warning' || !isAppInitiatedAction??)>
            <div class="${properties.kcAlertClass!} pf-m-${(message.type = 'error')?then('danger', message.type)}"<#if message.type = 'error'> role="alert"</#if>>
                <div class="${properties.kcAlertIconClass!}">
                    <#if message.type = 'success'><span class="${properties.kcFeedbackSuccessIcon!}"></span></#if>
                    <#if message.type = 'warning'><span class="${properties.kcFeedbackWarningIcon!}"></span></#if>
                    <#if message.type = 'error'><span class="${properties.kcFeedbackErrorIcon!}"></span></#if>
                    <#if message.type = 'info'><span class="${properties.kcFeedbackInfoIcon!}"></span></#if>
                </div>
                <span class="${properties.kcAlertTitleClass!} kc-feedback-text">${message.summary}</span>
            </div>
        </#if>

        <#nested "form">

        <#if auth?has_content && auth.showTryAnotherWayLink()>
          <form id="kc-select-try-another-way-form" action="${url.loginAction}" method="post" novalidate="novalidate">
              <input type="hidden" name="tryAnotherWay" value="on"/>
              <a id="try-another-way" href="javascript:document.forms['kc-select-try-another-way-form'].requestSubmit()"
                  class="${properties.kcButtonSecondaryClass} ${properties.kcButtonBlockClass} ${properties.kcMarginTopClass}">
                    ${msg("doTryAnotherWay")}
              </a>
          </form>
        </#if>

        <#if switchOrganizationEnabled?? && switchOrganizationEnabled>
          <form id="kc-switch-organization-form" action="${url.loginAction}" method="post" novalidate="novalidate">
              <input type="hidden" name="switchOrganization" value="true"/>
              <a id="switch-organization" href="javascript:document.forms['kc-switch-organization-form'].requestSubmit()"
                  class="${properties.kcButtonSecondaryClass} ${properties.kcButtonBlockClass} ${properties.kcMarginTopClass}">
                    ${msg("doSwitchOrganization")}
              </a>
          </form>
        </#if>

          <div class="${properties.kcLoginMainFooter!}">
              <#nested "socialProviders">

              <#-- Staff accounts are provisioned by a national administrator, so the portal
                   client does not offer self-registration (a self-registered account is a
                   citizen, which has no portal workspace). Presentation only: registration
                   remains enabled for the mobile client. -->
              <#if displayInfo && !slIsPortal>
                  <div id="kc-info" class="${properties.kcLoginMainFooterBand!} ${properties.kcFormClass}">
                      <div id="kc-info-wrapper" class="${properties.kcLoginMainFooterBandItem!}">
                          <#nested "info">
                      </div>
                  </div>
              </#if>
          </div>
      </div>

        <div class="${properties.kcLoginMainFooter!}">
            <@loginFooter.content/>
        </div>
    </main>

    <aside class="sl-intro" aria-labelledby="sl-intro-title">
      <#if slIsPortal>
        <p class="sl-intro__eyebrow">${msg("slStaffEyebrow")}</p>
        <h2 id="sl-intro-title" class="sl-intro__title">${msg("slStaffTitle")}</h2>
        <p class="sl-intro__text">${msg("slStaffText")}</p>
        <ul class="sl-roles">
          <li class="sl-roles__item">
            <span class="sl-roles__name">${msg("slRoleLandOfficer")}</span>
            <span class="sl-roles__arrow" aria-hidden="true">&rarr;</span>
            <span class="sl-roles__dest">${msg("slWorkspaceOfficer")}</span>
          </li>
          <li class="sl-roles__item">
            <span class="sl-roles__name">${msg("slRoleDistrictAdmin")}</span>
            <span class="sl-roles__arrow" aria-hidden="true">&rarr;</span>
            <span class="sl-roles__dest">${msg("slWorkspaceOfficer")}</span>
          </li>
          <li class="sl-roles__item">
            <span class="sl-roles__name">${msg("slRoleNationalAdmin")}</span>
            <span class="sl-roles__arrow" aria-hidden="true">&rarr;</span>
            <span class="sl-roles__dest">${msg("slWorkspaceAdmin")}</span>
          </li>
        </ul>
      <#else>
        <p class="sl-intro__eyebrow">${msg("slGenericEyebrow")}</p>
        <h2 id="sl-intro-title" class="sl-intro__title">${msg("slGenericTitle")}</h2>
        <p class="sl-intro__text">${msg("slGenericText")}</p>
      </#if>
      <div class="sl-intro__foot">
        <ul class="sl-assurances">
          <li>${msg("slAssuranceOidc")}</li>
          <li>${msg("slAssurancePassword")}</li>
        </ul>
        <#if slIsPortal><p class="sl-intro__note">${msg("slStaffFoot")}</p></#if>
      </div>
    </aside>
  </div>
</div>

<footer class="sl-footer">
  <p>${msg("slFooter")}</p>
</footer>
</body>
</html>
</#macro>
