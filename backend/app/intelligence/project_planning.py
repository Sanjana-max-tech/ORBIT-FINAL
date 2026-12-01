"""Decompose approved design artifacts and validate the resulting task graph."""
from collections import Counter, defaultdict
from hashlib import sha256

from app.intelligence.architecture_artifacts import design_elements

GROUPS = {
    "components": ("backend", "Build", "Software developer"),
    "apis": ("api_integration", "Implement", "API engineer"),
    "entities": ("database", "Create schema for", "Database engineer"),
    "security_controls": ("security", "Implement control", "Security engineer"),
    "integrations": ("api_integration", "Integrate", "Integration engineer"),
    "runtime_services": ("infrastructure", "Provision", "Platform engineer"),
    "operational_controls": ("infrastructure", "Configure", "Operations engineer"),
    "decisions": ("documentation", "Document", "Technical writer"),
}
MILESTONES = {
    "foundations": "Engineering foundations ready",
    "build": "Application implementation ready",
    "verify": "Verification complete",
    "release": "Deployment candidate ready",
}
PHASES = {"database": "foundations", "security": "foundations", "infrastructure": "foundations",
          "testing": "verify", "deployment": "release"}
PLAN_ASSUMPTIONS = [
    "Effort is engineering work in hours. Team capacity, overlap, availability and dates require separate scheduling.",
    "Approved architecture is available to the delivery team. Re-estimate after contract or environment changes.",
]


def task_id(group, identifier):
    return "TASK-" + sha256(f"{group}\0{identifier}".encode()).hexdigest()[:20].upper()


def _row(code, title, category, role, detail, refs, requirements, criteria, *, priority=None, weight=0, uncertain=False):
    complexity = "high" if weight >= 4 else "medium" if weight >= 2 else "low"
    low, high = {"low": (2, 5), "medium": (4, 10), "high": (8, 18)}[complexity]
    if uncertain:
        high += 6
    return {
        "task_id": code, "name": title[:255], "description": detail, "category": category, "human_role": role,
        "priority": priority or ("high" if category == "security" else "medium"),
        "priority_reason": ("Highest explicit priority among the linked requirements." if priority else
                            "Security control gates protected work." if category == "security" else "Standard delivery priority."),
        "complexity": complexity,
        "estimated_effort": {"minimum_hours": low, "maximum_hours": high, "confidence": "low" if uncertain else "medium",
                             "origin": "system", "assumptions": [
                                 f"Range reflects {complexity} complexity from interfaces, data fields, controls and tests.",
                                 "Includes implementation and local verification. External approval lead times are separate."
                                 if not uncertain else "External contracts or operating assumptions need confirmation.",
                             ]},
        "acceptance_criteria": [{"description": line, "basis": basis} for line, basis in criteria],
        "definition_of_done": ["Deliver the named artifact and attach verification evidence.",
                               "Resolve review findings and link the change to the approved design."],
        "required_skills": [category.replace("_", " "), "testing"],
        "required_input": ", ".join(f"{group}: {', '.join(items)}" for group, items in refs.items()),
        "expected_output": title,
        "architecture_refs": refs, "requirement_codes": requirements, "dependencies": [],
    }


def _artifact_detail(group, item):
    if group == "components":
        return item.description, item.responsibilities or [item.description]
    if group == "apis":
        route = f"{item.method.upper()} {item.endpoint}"
        checks = [f"Validate the request and response against the approved contract for {route}.",
                  *(f"Verify the documented {code} response." for code in item.error_responses)]
        if item.authentication_required:
            checks.append(f"Enforce the authorization policy: {item.authorization_requirements}")
        return f"{item.purpose}. Implement {route} in {item.owner_component_id}.", checks
    if group == "entities":
        fields = ", ".join(f"{field.name} ({field.data_type})" for field in item.attributes)
        return f"Add {item.name} to the application database with {fields}.", [
            f"Create the approved fields and primary key ({', '.join(item.primary_keys)}).",
            f"Check ownership by {item.data_owner} and the {item.sensitivity} sensitivity classification.",
        ]
    if group == "security_controls":
        return item.policy, [f"Verify the approved policy: {item.policy}"]
    if group == "integrations":
        return f"{item.description} Integrate {item.external_system} using {item.authentication}.", [
            f"Verify the approved data exchange: {', '.join(item.data_exchanged) or 'confirm data before integration'}.",
            f"Exercise failure handling: {item.failure_behavior}",
            f"Verify retries and timeouts: {item.retry} / {item.timeout}.",
        ]
    if group == "runtime_services":
        return f"Provision {item.name} within {item.network_boundary}.", [
            f"Confirm the runtime is reachable only inside its approved boundary.",
            f"Exercise readiness and failure recovery: {item.health_check} {item.failure_behavior}",
        ]
    if group == "operational_controls":
        return f"{item.description} Verify ownership with {item.responsibility}.", [item.description]
    return f"Record the disposition of {item.title} in the implementation notes.", [
        "Document the decision, status, rationale and trade-offs with the approved ADR reference.",
    ]


def build_work(architecture, analysis):
    design = design_elements(architecture)
    requirements = {item["requirement_id"]: item for item in analysis["requirements"]}
    priorities = {value: i for i, value in enumerate(("low", "medium", "high", "critical"))}
    component_modules = {item.component_id: item.module_id for item in architecture.system.components}
    module_names = {item.id: item.name for item in architecture.modules}
    tasks = {}
    addresses = {}

    def put(group, identifier, row, module=None):
        addresses[group, identifier] = row["task_id"]
        phase = PHASES.get(row["category"], "build")
        name = module_names.get(module) or {
            "foundations": "Shared infrastructure and controls", "build": "Shared design and integration",
            "verify": "System verification", "release": "Release and rollback",
        }[phase]
        row.update(milestone_id=phase, package_id=f"{phase}/{module or 'shared'}", package_name=name)
        tasks[row["task_id"]] = row

    for group, (category, verb, role) in GROUPS.items():
        for identifier, item in design[group]:
            name = getattr(item, "name", None) or getattr(item, "title", None) or f"{item.method} {item.endpoint}"
            codes = sorted(set(item.related_requirement_ids) & requirements.keys())
            explicit = [requirements[code].get("priority") for code in codes]
            priority = max((p for p in explicit if p in priorities), key=priorities.get, default=None)
            refs = {group: [identifier]}
            task_category = category
            module = None
            if group == "components":
                module = item.module_id
                refs["modules"] = [module] if module else []
                refs["interfaces"] = item.provided_interfaces + item.required_interfaces
                if any(word in item.component_type.casefold() for word in ("frontend", "user interface", "client")):
                    task_category, role_name = "frontend", "Frontend engineer"
                else:
                    role_name = role
            else:
                role_name = role
            if group == "apis":
                module = component_modules.get(item.owner_component_id)
                refs.update(components=[item.owner_component_id], entities=item.entity_ids)
                if item.authorization_control_id:
                    refs["security_controls"] = [item.authorization_control_id]
            if group == "entities":
                module = item.data_owner
            detail, checks = _artifact_detail(group, item)
            criteria = [(check, f"{group}/{identifier}") for check in checks if check.strip()]
            if group == "components":
                criteria.extend((criterion["description"], code) for code in codes
                                for criterion in requirements[code].get("acceptance_criteria", []) if criterion.get("description"))
            weight = 1 + (len(checks) > 2) + len(item.related_requirement_ids) // 3
            weight += 2 if group == "integrations" or (group == "apis" and item.authentication_required) else 0
            weight += len(item.attributes) // 5 if group == "entities" else 0
            uncertain = ((group == "integrations" and item.status != "confirmed") or
                         (group == "entities" and item.sensitivity == "unknown"))
            row = _row(task_id(group, identifier), f"{verb} {name}", task_category, role_name, detail, refs, codes,
                       criteria, priority=priority, weight=weight, uncertain=uncertain)
            if group == "components":
                row["required_skills"] = list(dict.fromkeys([*item.technology_choices, *row["required_skills"]]))
            if group == "apis" and item.authentication_required:
                row["security_constraints"] = [item.authorization_requirements]
            if group == "integrations":
                row["security_constraints"] = item.security_constraints
            if group == "security_controls":
                row["security_constraints"] = [item.policy]
            put(group, identifier, row, module)

    def depend(row, refs):
        row["dependencies"] = sorted(set(row["dependencies"]) | {addresses[ref] for ref in refs if ref in addresses}
                                     - {row["task_id"]})

    for identifier, component in design["components"]:
        row = tasks[addresses["components", identifier]]
        depend(row, [("components", key) for key in component.dependencies])
    for identifier, api in design["apis"]:
        row = tasks[addresses["apis", identifier]]
        depend(row, [("components", api.owner_component_id), ("security_controls", api.authorization_control_id),
                     *(("entities", key) for key in api.entity_ids)])
    for identifier, entity in design["entities"]:
        if not entity.foreign_keys:
            continue
        targets = sorted({key.get("target_entity") or key.get("references") for key in entity.foreign_keys} - {None})
        row = _row(task_id("foreign_keys", identifier), f"Add {entity.name} relationship constraints", "database", "Database engineer",
                   f"Add and verify the approved foreign keys for {entity.name}.", {"entities": [identifier, *targets]},
                   entity.related_requirement_ids, [("Migration enforces the declared foreign keys and rejects invalid references.", identifier)],
                   weight=2)
        put("foreign_keys", identifier, row, entity.data_owner)
        depend(row, [("entities", key) for key in [identifier, *targets]])
    for identifier, api in design["apis"]:
        depend(tasks[addresses["apis", identifier]], [("foreign_keys", key) for key in api.entity_ids])
    for identifier, service in design["runtime_services"]:
        depend(tasks[addresses["runtime_services", identifier]], [("runtime_services", key) for key in service.dependencies])
    for identifier, control in design["operational_controls"]:
        depend(tasks[addresses["operational_controls", identifier]], [("runtime_services", key) for key in control.service_ids])

    # Approved SRS dependencies constrain work on distinct components.
    comp_by_code = defaultdict(list)
    for identifier, component in design["components"]:
        for code in component.related_requirement_ids:
            comp_by_code[code].append(identifier)
    for edge in (analysis.get("engineering") or {}).get("dependencies", []):
        source = comp_by_code.get(edge.get("source"), [])
        targets = set(comp_by_code.get(edge.get("target"), []))
        if len(source) == len(targets) == 1:
            for owner in source:
                depend(tasks[addresses["components", owner]], [("components", key) for key in targets - {owner}])

    implementation = list(tasks.values())
    for identifier, component in design["components"]:
        codes = set(component.related_requirement_ids)
        scope = [item for item in implementation if identifier in item["architecture_refs"].get("components", [])
                 or codes & set(item["requirement_codes"]) and item["category"] in {"security", "api_integration", "database"}]
        criteria = [(criterion["description"], code) for code in sorted(codes & requirements.keys())
                    for criterion in requirements[code].get("acceptance_criteria", []) if criterion.get("description")]
        criteria.append((f"Automated checks for {component.name} cover expected behavior and applicable failure paths.", identifier))
        row = _row(task_id("testing", identifier), f"Verify {component.name}", "testing", "Quality engineer",
                   f"Automate verification of the approved requirements and contracts for {component.name}.",
                   {"components": [identifier]}, sorted(codes), criteria, weight=2 + len(criteria) // 3)
        row["test_requirements"] = sorted(codes)
        row["dependencies"] = [item["task_id"] for item in scope]
        put("testing", identifier, row, component.module_id)
    services = [identifier for identifier, _ in design["runtime_services"]]
    if services:
        row = _row(task_id("release", "candidate"), "Verify deployment and rollback", "deployment", "Release engineer",
                   "Prepare a deployment candidate for the approved runtime topology.",
                   {"runtime_services": services}, [],
                   [("Verify deployment, health checks and applicable backup and rollback procedures in a test environment.", "architecture deployment")],
                   weight=3, uncertain=bool(architecture.design_assumptions))
        row["dependencies"] = list(tasks)
        put("release", "candidate", row)

    represented = {task["milestone_id"] for task in tasks.values()}
    milestones = {}
    previous = None
    for phase, name in MILESTONES.items():
        if phase not in represented:
            continue
        milestones[phase] = {
            "id": phase, "name": name,
            "deliverables": list(dict.fromkeys(row["package_name"] for row in tasks.values() if row["milestone_id"] == phase)),
            "completion_criteria": ["All listed tasks have acceptance and verification evidence."],
            "dependencies": [previous] if previous else [],
        }
        previous = phase
    return list(tasks.values()), milestones


def schedule(rows, *, id_key="task_id"):
    """Return validation and dependency estimates for a DAG, including disconnected work."""
    items = {item[id_key]: item for item in rows}
    issues = []
    if len(items) != len(rows):
        issues.append("Duplicate identifiers in the dependency graph.")
    graph = {code: set(item["dependencies"]) for code, item in items.items()}
    for code, deps in graph.items():
        if len(deps) != len(items[code]["dependencies"]):
            issues.append(f"{code} has duplicate dependencies.")
        if code in deps:
            issues.append(f"{code} depends on itself.")
        if deps - items.keys():
            issues.append(f"{code} references missing or retired tasks: {', '.join(sorted(deps - items.keys()))}.")
    remaining = {code: deps.copy() for code, deps in graph.items()}
    layers, order = [], []
    while remaining and not issues:
        ready = sorted(code for code, deps in remaining.items() if not deps)
        if not ready:
            issues.append(f"Dependency cycle affects {', '.join(sorted(remaining))}.")
            break
        layers.append(ready)
        order.extend(ready)
        remaining = {code: deps - set(ready) for code, deps in remaining.items() if code not in ready}
    if issues or not rows or id_key != "task_id":
        return order, issues, {}

    finishes = {"minimum_hours": {}, "maximum_hours": {}}
    parents = {}
    totals = {}
    for bound, values in finishes.items():
        for code in order:
            parent = max(sorted(graph[code]), key=values.get, default=None)
            values[code] = (values[parent] if parent else 0) + items[code]["estimated_effort"][bound]
            if bound == "maximum_hours":
                parents[code] = parent
        totals[bound] = max(values.values(), default=0)
    end = max(order, key=finishes["maximum_hours"].get)
    chain = []
    while end:
        chain.append(end)
        end = parents[end]
    downstream = defaultdict(list)
    for code, deps in graph.items():
        for prerequisite in deps:
            downstream[prerequisite].append(code)
    tail = {}
    for code in reversed(order):
        tail[code] = items[code]["estimated_effort"]["maximum_hours"] + max((tail[x] for x in downstream[code]), default=0)
    critical = [code for code in order if
                finishes["maximum_hours"][code] - items[code]["estimated_effort"]["maximum_hours"] + tail[code]
                == totals["maximum_hours"]]
    return order, issues, {
        "critical_path": chain[::-1], "critical_tasks": critical, "dependency_path_hours": totals,
        "total_effort_hours": {key: sum(item["estimated_effort"][key] for item in rows) for key in finishes},
        "parallel_groups": [layer for layer in layers if len(layer) > 1],
        "bottlenecks": [{"task_id": code, "direct_dependents": len(downstream[code])} for code in critical
                        if len(downstream[code]) > 1],
    }


def analyze_plan(tasks, milestones, architecture, requirements):
    findings = []

    def issue(severity, code, message):
        findings.append({"severity": severity, "code": code, "message": message})

    ratings_valid = True
    labels = Counter()
    for task in tasks:
        labels[(task["category"], task["name"].strip().casefold(), repr(task["architecture_refs"]))] += 1
        if not task["description"].strip() or not any(item["description"].strip() for item in task["acceptance_criteria"]):
            issue("BLOCKER", "incomplete_task", f"{task['task_id']} needs a description and acceptance criteria.")
        if not any(item.strip() for item in task["definition_of_done"]):
            issue("BLOCKER", "missing_done", f"{task['task_id']} needs a definition of done.")
        effort = task["estimated_effort"]
        if effort["minimum_hours"] < 1 or effort["maximum_hours"] < effort["minimum_hours"]:
            ratings_valid = False
            issue("BLOCKER", "invalid_effort", f"{task['task_id']} has an invalid effort range.")
        if task["milestone_id"] not in milestones:
            issue("BLOCKER", "invalid_milestone", f"{task['task_id']} has no valid milestone.")
    if any(count > 1 for count in labels.values()):
        issue("BLOCKER", "duplicate_task", "Multiple tasks duplicate a title, category and architecture scope.")
    order, dependency_errors, path = schedule(tasks) if ratings_valid else ([], [], {})
    for error in dependency_errors:
        issue("BLOCKER", "task_dependency", error)
    for error in schedule(list(milestones.values()), id_key="id")[1]:
        issue("BLOCKER", "milestone_dependency", error)
    for milestone in milestones.values():
        if not any(item.strip() for item in milestone["deliverables"]) or not any(item.strip() for item in milestone["completion_criteria"]):
            issue("BLOCKER", "milestone_incomplete", f"{milestone['name']} needs deliverables and completion criteria.")
    design = design_elements(architecture)
    coverage = defaultdict(set)
    for task in tasks:
        for group, ids in task["architecture_refs"].items():
            coverage[group].update(ids)
    for group in GROUPS:
        missing = {identifier for identifier, _ in design[group]} - coverage[group]
        if missing:
            issue("BLOCKER", "uncovered_architecture", f"Uncovered {group}: {', '.join(sorted(missing))}.")
    required_codes = {item["requirement_id"] for item in requirements if item.get("priority") != "low"}
    mapped = {code for task in tasks for code in task["requirement_codes"]}
    if required_codes - mapped:
        issue("BLOCKER", "uncovered_requirements", f"Uncovered requirements: {', '.join(sorted(required_codes - mapped))}.")
    categories = {item["category"] for item in tasks}
    for category, required in (("security", architecture.security_controls), ("deployment", architecture.runtime_services),
                               ("testing", architecture.system.components)):
        if required and category not in categories:
            issue("BLOCKER", "required_task_category", f"Add {category} work to the plan.")
    if not tasks:
        issue("BLOCKER", "empty_plan", "The plan contains no engineering tasks.")
    if any(item["estimated_effort"]["confidence"] == "low" for item in tasks):
        issue("WARNING", "effort_uncertainty", "Some ranges depend on unresolved design or integration assumptions.")
    issue("INFORMATION", "capacity_unknown", "The dependency path assumes work can start when its prerequisites finish. Capacity is unconfirmed.")
    return {"ready": not any(item["severity"] == "BLOCKER" for item in findings), "findings": findings}, order, path
