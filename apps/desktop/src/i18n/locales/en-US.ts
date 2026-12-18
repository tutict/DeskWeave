/**
 * English (en-US) message catalog.
 *
 * This file is the *schema*: `zh-CN.ts` is annotated with `MessageSchema`, so a
 * key that is missing, renamed or misspelled in the Chinese catalog fails
 * `tsc --noEmit --runExternalCode` instead of silently falling back at runtime.
 *
 * Conventions
 * -----------
 * - Pluralised strings use vue-i18n's `one | other` form and are called as
 *   `t(key, { count }, count)`.
 * - Runtime identifiers stay in DOM attributes and diagnostics. Their visible
 *   labels are translated in both languages.
 * - User-authored names, paths and queries remain data, not translation keys.
 */
const enUS = {
  common: {
    refresh: "Refresh",
    refreshing: "Refreshing…",
    retry: "Retry",
    clear: "Clear",
    copy: "Copy",
    copied: "Copied",
    loading: "Loading…",
    somethingWentWrong: "Something went wrong",
    unknownError: "unknown error",
    details: "Details",
    unknownTime: "Unknown time",
    units: {
      bytes: "{value} B",
      kilobytes: "{value} KB",
      megabytes: "{value} MB",
      gigabytes: "{value} GB",
      terabytes: "{value} TB",
    },
  },

  app: {
    // Product name: intentionally identical in every catalog.
    name: "DeskWeave",
    tagline: "Local-first agent desktop infrastructure",
    runtime: "runtime",
    via: "via {source}",
    connection: { http: "local connection", tauri: "desktop connection" },
    sections: "Sections",
    contactingRuntime: "Contacting the local runtime…",
    runtimeUnavailable: "Runtime unavailable",
    tabs: {
      overview: "Overview",
      tasks: "Tasks",
      references: "References",
      plugins: "Plugins",
      logs: "Logs & preview",
      settings: "Settings",
    },
  },

  overview: {
    title: "Overview",
    description: "Runtime health and registered adapters at a glance.",
    healthTitle: "Runtime health",
    healthMeta: "v{version} · schema {schema}",
    database: "Database",
    uptime: "Uptime",
    uptimeValue: "{seconds}s",
    adaptersTitle: "Adapters",
    adaptersRegistered: "{count} registered",
  },

  adapters: {
    emptyTitle: "No adapters registered",
    emptyDescription:
      "Adapters appear here once the runtime registers them. Nothing is connected yet.",
    builtins: {
      browser: {
        name: "Browser",
        description: "Find reference images on the web and collect candidates for review.",
        capabilities: {
          collect_reference_images: {
            name: "Collect reference images",
            description:
              "Search for candidate images. Downloads are saved locally for your review.",
          },
        },
      },
      blender: {
        name: "Blender",
        description: "Create reference planes in Blender from the images you select and confirm.",
        capabilities: {
          create_reference_plane: {
            name: "Create reference planes",
            description:
              "Turn confirmed images into textured reference planes and save a .blend scene.",
          },
        },
      },
      wikimedia: {
        name: "Wikimedia Commons",
        description: "Find reference images on Wikimedia Commons with their licence information.",
        capabilities: {
          collect_reference_images: {
            name: "Collect reference images",
            description:
              "Search Commons for image candidates and their licences, then save them locally.",
          },
        },
      },
      filesystem: {
        name: "Filesystem",
        description: "Read files and folders within the directories you have allowed.",
        capabilities: {
          list_dir: {
            name: "List folder contents",
            description: "List entries in an allowed folder.",
          },
          read_text: {
            name: "Read text files",
            description: "Read a UTF-8 text file in an allowed folder.",
          },
        },
      },
    },
  },

  runtime: {
    components: {
      database: "Database",
      events: "Event bus",
      permissions: "Permissions",
      recovery: "Recovery",
    },
    messages: {
      database_connected: "Connected",
      database_unavailable: "The database is unavailable.",
      event_subscribers: "{count} subscriber | {count} subscribers",
      policy_active: "Permission policy enabled",
      recovery_pending: "Recovery has not run yet.",
      recovery_empty: "No interrupted tasks found.",
      recovery_completed:
        "Checked {count} interrupted task; errors: {failed}. | Checked {count} interrupted tasks; errors: {failed}.",
    },
    recoveryActions: {
      never_started: "Task had not started",
      collection_interrupted: "Collection was interrupted",
      resumed_partial_collection: "Collected images are ready for review",
      recorded_execution: "Recorded execution restored",
      verified_output: "Existing output verified",
      confirmation_required: "Confirmation is required again",
      error: "Recovery needs attention",
      unknown: "Task state checked",
    },
  },

  tasks: {
    title: "Workflow tasks",
    description: "Track task status and the latest update.",
    total: "{count} task | {count} tasks",
    emptyTitle: "No workflow tasks yet",
    emptyDescription: "Your workflow tasks will appear here when you create them.",
    emptyAction: "Collect reference images",
    referenceName: "Collect reference images: {query}",
    columnTask: "Task",
    columnStatus: "Status",
    columnRun: "Run",
    columnUpdated: "Updated",
  },

  logs: {
    title: "Execution logs and preview",
    description:
      "Execution records and output previews will appear here. This page is still being developed.",
    emptyTitle: "Logs and preview are still in development",
    emptyDescription:
      "Execution records and artifact previews will appear here in chronological order once connected.",
  },

  plugins: {
    title: "WASM plugins",
    description:
      "Import local plugins, review their requested host capabilities, approve an exact subset, and activate them for this app session.",
    importLabel: "Local plugin package",
    importPlaceholder: "Choose a folder containing one manifest and one .wasm module",
    chooseFolder: "Choose folder and import",
    dialogTitle: "Import a WASM plugin",
    importing: "Importing…",
    desktopOnly: "Plugin folders can only be imported in the DeskWeave desktop app.",
    loading: "Loading plugins…",
    emptyTitle: "No local plugins",
    emptyDescription: "Import a plugin folder to inspect and approve it here.",
    id: "Plugin id",
    version: "Version",
    hash: "Content hash",
    publisherNotice:
      "Publisher identity is not verified. The hash proves content, not who published it.",
    requested: "Requested host capabilities",
    saveApproval: "Save approval",
    activate: "Activate this session",
    activateUnavailable: "Save approval to activate.",
    revoke: "Revoke",
    uninstall: "Uninstall",
    states: {
      installed: "Installed",
      approved: "Approved",
      active: "Active",
      revoked: "Revoked",
      uninstalled: "Uninstalled",
      discovered: "Discovered",
      unknown: "Unknown state",
    },
  },

  settings: {
    title: "Settings",
    pageDescription: "Configure the interface appearance and language, and inspect the runtime.",
    runtimeTitle: "Runtime",
    runtimeDescription: "These values are reported by the local runtime and are read-only.",
    version: "Version",
    schemaVersion: "Schema version",
    database: "Database",
    languageTitle: "Language",
    languageDescription:
      "Interface language. A change takes effect immediately and is remembered the next time the app starts.",
    languageLabel: "Interface language",
    appearanceTitle: "Appearance",
    appearanceDescription:
      "Choose the interface palette. Changes apply immediately and are remembered.",
    themeLabel: "Theme",
    themeGroupLabel: "Appearance theme",
    themeSystem: "System",
    themeLight: "Light",
    themeDark: "Dark",
    themeSystemHint: "Following system ({theme})",
  },

  references: {
    title: "Reference collection",
    intro:
      "The browser connector searches for reference images and stores them locally. Nothing is sent to Blender until you select the images and confirm.",
    searchQuery: "Search query",
    searchPlaceholder: "e.g. anime character turnaround sheet",
    candidatesLabel: "Candidates",
    limitInvalid: "Choose a whole number between {min} and {max}.",
    collect: "Collect references",
    working: "Working…",
    loadingTasks: "Loading tasks…",
    loadFailed: "Could not load tasks",
    emptyTitle: "No reference tasks yet",
    emptyDescription:
      "Start a collection above. Candidates appear here for review before anything is sent to Blender.",
    emptyAction: "Start a search",
    candidateCount: "{count} candidate | {count} candidates",
    updatedAt: "updated {timestamp}",
    collecting: "Collecting and downloading candidates…",
    recoveryNote: "Recovered after an interruption: {action}.",
    failuresHead: "{count} candidate could not be saved | {count} candidates could not be saved",
    selectHint:
      "Select the images this task should use. Confirming runs Blender once for this selection.",
    planeName: "Plane name (optional)",
    planeNamePlaceholder: "ReferencePlane",
    selectedCount: "{count} selected",
    cancelTask: "Cancel task",
    confirm: "Confirm and continue",
    confirming: "Confirming…",
    confirmed:
      "Confirmed {timestamp} · {plane} with {count} image. | Confirmed {timestamp} · {plane} with {count} images.",
    planeFallback: "reference plane",
    blendScene: "Blender scene",
    blendArtifact: "blend artifact {id}",
    createdAt: "created {timestamp}",
    sizeUnknown: "size unknown",
    objectCount: "{count} object: | {count} objects:",
    blendNote:
      "A .blend file cannot be previewed in the browser; open it in Blender or reveal it on disk.",
    showInFolder: "Show in folder",
    openInBlender: "Open in Blender",
    missingArtifact:
      "The scene was recorded as {id} but that artifact is no longer in the store, so it cannot be opened.",
    blendWarning: "The scene was produced but could not be registered in the artifact store.",
    untitledCandidate: "Untitled candidate",
    select: "Select {title}",
    deselect: "Deselect {title}",
    loadingPreview: "Loading preview…",
    openSourcePage: "Open source page",
  },

  /**
   * Runtime vocabulary (task states, health states, adapter states, risk
   * levels). Both locales use readable labels. Original codes stay in attributes.
   */
  status: {
    ok: "OK",
    degraded: "Degraded",
    error: "Error",
    connected: "Connected",
    connecting: "Connecting",
    disconnected: "Disconnected",
    disconnecting: "Disconnecting",
    running: "Running",
    pending: "Pending",
    waiting_for_confirmation: "Awaiting confirmation",
    succeeded: "Succeeded",
    failed: "Failed",
    cancelled: "Cancelled",
    stopped: "Stopped",
    unknown: "Unknown",
    unrecognized: "Unknown state",
    not_configured: "Not configured",
    read_only: "Read only",
    low: "Low",
    moderate: "Moderate",
    high: "High",
    critical: "Critical",
  },

  errors: {
    unavailable: "The local runtime is unavailable.",
    unknown: "An unexpected error occurred.",
    codeUnknown: "The request failed with an unrecognised error code ({code}).",
    codes: {
      deskweave_error: "The runtime reported an internal error.",
      config_error: "The runtime is misconfigured.",
      validation_error: "The request was rejected because its payload is invalid.",
      not_found: "The requested item does not exist.",
      conflict: "The task cannot be changed in its current state.",
      lifecycle_error: "The operation is not allowed in the current lifecycle state.",
      persistence_error: "A storage operation failed.",
      adapter_error: "An adapter failed.",
      adapter_connection_error: "An adapter could not be connected.",
      adapter_execution_error: "An adapter failed while executing.",
      adapter_timeout_error: "An adapter operation timed out.",
      permission_denied: "This operation is not permitted.",
      insufficient_scope: "This connection does not have permission to access this resource.",
      unsafe_resource: "The resource was rejected by the safety checks.",
      browser_access_denied: "The site refused automated access. Open it manually and try again.",
      not_implemented: "This feature is not implemented yet.",
      artifact_open_failed: "The operating system could not open or reveal the file.",
      unauthorized: "The runtime rejected the request token.",
      method_not_allowed: "The runtime does not accept this request method on that endpoint.",
      runtime_error: "The runtime returned an error response that could not be parsed.",
      runtime_redirect_refused:
        "The runtime answered with an unexpected redirect, which was not followed.",
      internal_error: "The runtime hit an internal error.",
      preview_failed: "The preview could not be loaded.",
      interrupted: "The task was interrupted and did not finish.",
      no_candidates: "No usable candidates were found.",
      collection_failed: "Collecting reference images failed.",
      target_execution_failed: "Running Blender failed.",
      plugin_error: "The plugin operation failed.",
      plugin_not_found: "The plugin could not be found.",
      plugin_malformed: "The plugin module is invalid or incomplete.",
      plugin_abi_mismatch: "The plugin uses an interface version this host does not support.",
      plugin_invalid_input: "The input does not match the plugin's declared schema.",
      plugin_invalid_output: "The plugin returned output that does not match its declared schema.",
      plugin_timeout: "The plugin exceeded its execution time limit.",
      plugin_trapped: "The plugin stopped because it encountered a runtime error.",
      plugin_resource_exhausted: "The plugin exceeded its allowed computing resources.",
      plugin_capability_undeclared: "The plugin tried to use a host capability it did not declare.",
      plugin_capability_denied: "The plugin is not approved to use this host capability.",
      plugin_host_error: "A host capability failed while the plugin was running.",
      plugin_integrity: "The plugin content failed an integrity check.",
      plugin_install:
        "The plugin could not be installed because its version or manifest conflicts with the existing record.",
      plugin_not_approved: "This plugin has not been approved to run.",
      plugin_lifecycle: "This plugin action is not allowed in its current state.",
      plugin_store_locked: "Another process is using the plugin approval store.",
    },
  },
};

/** Shape every locale catalog must implement. */
export type MessageSchema = typeof enUS;

export default enUS;
