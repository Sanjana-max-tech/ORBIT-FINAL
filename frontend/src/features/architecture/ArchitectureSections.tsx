import { useId, type ReactNode } from "react";
import type { Architecture } from "../../api";
import { Json, StatusBadge } from "../../components/index";

function Lines({ label, values }: { label: string; values?: string[] }) {
  return values?.length ? <p><strong>{label}</strong> {values.join(" · ")}</p> : null;
}

function Section({ id, title, empty, children }: { id?: string; title: string; empty?: string; children?: ReactNode }) {
  return <details id={id} className="architecture-section">
    <summary>{title}</summary>
    <div className="architecture-section__body">{empty ? <p>{empty}</p> : children}</div>
  </details>;
}

export function ArchitectureSections({ arch }: { arch: Architecture }) {
  const prefix = useId();
  const design = arch.architecture;
  if (!design) return null;
  const { system, modules, interfaces, apis, database, security, integrations, deployment } = design;
  const validation = arch.validation;
  const traces = Object.entries(validation?.traceability ?? {});
  const contract = validation?.api_contract;
  const sectionId = (label: string) => `${prefix}-${label.toLowerCase()}`;

  return <div className="architecture-sections">
    {system?.overview && <p>{system.overview}</p>}
    <nav className="obsidian-architecture__sections" aria-label="Architecture sections">
      {["Core", "Application", "Data", "API", "Security", "Deployment", "Operations"].map((label) => (
        <a key={label} className="obsidian-outline" href={`#${sectionId(label)}`} onClick={(event) => {
          const section = document.getElementById(sectionId(label));
          if (!(section instanceof HTMLDetailsElement)) return;
          event.preventDefault();
          section.open = true;
          section.querySelector("summary")?.focus({ preventScroll: true });
          section.scrollIntoView({ block: "start" });
        }}>{label}</a>
      ))}
    </nav>
    <Section id={sectionId("Core")} title="Architecture drivers" empty={design.drivers?.length ? undefined : "No drivers recorded."}>
      {design.drivers?.map(driver => <div key={driver.id}>
        <h4>{driver.name}</h4>
        <p>{driver.description}</p>
        <p><strong>{driver.priority} priority</strong> · {driver.implications}</p>
        <Lines label="Requirements" values={driver.related_requirement_ids} />
        <Lines label="Constraints" values={driver.constraints} />
      </div>)}
      <Lines label="Open design assumptions" values={design.design_assumptions} />
    </Section>

    <Section title="Architecture strategy and alternatives"
      empty={system?.architectural_style || (design.technology as { alternatives_considered?: unknown[] } | undefined)?.alternatives_considered?.length
        ? undefined : "No architecture strategy alternatives are recorded in this version."}>
      {system?.architectural_style && <><h4>Selected style</h4><p>{system.architectural_style}</p></>}
      {(design.technology as { alternatives_considered?: Array<{ category?: string; technology?: string; rationale?: string; related_requirement_ids?: string[] }> } | undefined)?.alternatives_considered?.map((alternative, index) => <div key={`${alternative.category}-${alternative.technology}-${index}`}>
        <h4>{alternative.technology ?? "Technology alternative"}</h4>
        {alternative.category && <p>{alternative.category}</p>}
        {alternative.rationale && <p>{alternative.rationale}</p>}
        <Lines label="Requirements" values={alternative.related_requirement_ids} />
      </div>)}
    </Section>
    <Section title="Quality attribute scenarios" empty="Structured quality attribute scenarios are not included in the saved architecture contract." />

    <Section id={sectionId("Application")} title="Application architecture" empty={system?.components.length ? undefined : "No components recorded."}>
      <p>{system?.architectural_style}</p>
      {modules?.map(module => <div key={module.id}>
        <h4>{module.name} <small>{module.id}</small></h4>
        <p>{module.description}</p>
        <Lines label="Module dependencies" values={module.dependencies} />
        <Lines label="Interfaces" values={module.interfaces} />
        <Lines label="Data ownership" values={module.data_ownership} />
        <Lines label="Security considerations" values={module.security_considerations} />
      </div>)}
      <h4>Components</h4>
      {system?.components.map(component => <div key={component.component_id}>
        <h4>{component.name} <small>{component.component_id}</small></h4>
        <p>{[component.component_type, component.module_id, component.runtime_boundary].filter(Boolean).join(" · ")}</p>
        <p>{component.description}</p>
        <Lines label="Responsibilities" values={component.responsibilities} />
        <Lines label="Dependencies" values={component.dependencies} />
        <Lines label="Provided interfaces" values={component.provided_interfaces} />
        <Lines label="Required interfaces" values={component.required_interfaces} />
        <Lines label="Technology" values={component.technology_choices} />
        <Lines label="Requirements" values={component.related_requirement_ids} />
      </div>)}
      {interfaces?.map(item => <p key={item.id}><strong>{item.name}</strong> ({item.owner_component_id}) · {item.contract}</p>)}
    </Section>

    <Section id={sectionId("API")} title="API architecture" empty={apis?.length ? undefined : "No API endpoints declared."}>
      {apis?.map(api => <div key={api.api_id || `${api.method} ${api.endpoint}`}>
        <h4><code>{api.method} {api.endpoint}</code></h4>
        <p>{api.purpose}</p>
        <p>{api.authentication_required ? `Protected · ${api.authorization_requirements || "Authorization pending"}` : "Public"}</p>
        <Lines label="Owner and policy" values={[api.owner_component_id, api.authorization_control_id ?? ""].filter(Boolean)} />
        <Lines label="Entity references" values={api.entity_ids} />
        <Lines label="Validation" values={api.validation_rules} />
        <details><summary>Request, response and error schemas</summary>
          <Json value={{ request: api.request_schema, path_parameters: api.path_parameters,
            response: api.response_schema, errors: api.error_responses }} />
        </details>
      </div>)}
      {contract && <details><summary>OpenAPI 3.1 contract</summary>
        <a className="btn btn--secondary btn--sm" download={`architecture-v${arch.version}-openapi.json`}
          href={`data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(contract, null, 2))}`}>Download contract</a>
        <Json value={contract} />
      </details>}
    </Section>

    <Section id={sectionId("Data")} title="Data architecture">
      {(database?.selection || database?.justification) && <p>{[database.selection, database.justification].filter(Boolean).join(" · ")}</p>}
      {!database?.entities.length && <p>No persistent entities declared.</p>}
      {database?.entities.map(entity => <div key={entity.entity_id}>
        <h4>{entity.name} <small>{entity.entity_id}</small></h4>
        <p>{entity.description}</p>
        <p>{entity.data_owner} · {entity.sensitivity}</p>
        <div className="architecture-scroll" tabIndex={0} aria-label={`${entity.name} attributes`}>
          <table className="data-table"><thead><tr><th scope="col">Attribute</th><th scope="col">Type</th><th scope="col">Nullable</th></tr></thead>
            <tbody>{entity.attributes.map(field => <tr key={field.name}>
              <td>{field.name}{entity.primary_keys.includes(field.name) && " (PK)"}</td><td>{field.data_type}</td><td>{field.nullable ? "Yes" : "No"}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <Lines label="Constraints" values={entity.constraints} />
        <Lines label="Indexes" values={entity.index_recommendations} />
        {entity.foreign_keys.length > 0 && <details><summary>Foreign keys</summary><Json value={entity.foreign_keys} /></details>}
      </div>)}
      <Lines label="Relationships" values={database?.relationships.map(item => `${item.from_entity} → ${item.to_entity} (${item.relationship})`)} />
      <Lines label="Database-wide constraints" values={database?.constraints} />
    </Section>

    <Section id={sectionId("Security")} title="Security architecture">
      <Lines label="Authentication" values={security?.authentication} />
      <Lines label="Authorization" values={security?.authorization} />
      <Lines label="Roles and permissions" values={security?.role_permissions} />
      {!security?.role_permissions?.length && <p>No role permissions recorded.</p>}
      <Lines label="Trust boundaries" values={security?.trust_boundaries} />
      <Lines label="Data protection" values={security?.data_protection} />
      <Lines label="Secret management" values={security?.secret_management} />
      <Lines label="Input validation" values={security?.input_validation} />
      <Lines label="API security" values={security?.api_security} />
      <Lines label="Threat considerations" values={security?.threat_considerations} />
      {design.security_controls?.map(control => <div key={control.id}>
        <h4>{control.name} <small>{control.id}</small></h4>
        <p>{control.policy}</p>
        <Lines label="Requirements" values={control.related_requirement_ids} />
        <Lines label="Risks" values={control.risk_references} />
      </div>)}
    </Section>

    <Section title="Integration architecture" empty={integrations?.length ? undefined : "No external integrations declared."}>
      {integrations?.map(item => <div key={item.id}>
        <h4>{item.external_system} <StatusBadge status={item.status} /></h4>
        <p>{item.description}</p>
        {item.evidence_reference && <p>Evidence {item.evidence_reference}</p>}
        <Lines label="Data exchanged" values={item.data_exchanged} />
        <p><strong>Authentication</strong> {item.authentication}</p>
        <p><strong>Failure handling</strong> {item.failure_behavior}</p>
        <p><strong>Retry</strong> {item.retry} · <strong>Timeout</strong> {item.timeout}</p>
        <Lines label="Security constraints" values={item.security_constraints} />
      </div>)}
    </Section>

    <Section id={sectionId("Deployment")} title="Deployment architecture">
      <p>{deployment?.topology}</p>
      <Lines label="Infrastructure" values={deployment?.infrastructure_dependencies} />
      <Lines label="Runtime requirements" values={deployment?.runtime_requirements} />
      <Lines label="Environment configuration" values={deployment?.environment_configuration} />
      <Lines label="Scaling considerations" values={deployment?.scaling_considerations} />
      {deployment?.database_deployment && <p><strong>Database</strong> {deployment.database_deployment}</p>}
      {design.runtime_services?.map(service => <div key={service.id}>
        <h4>{service.name} <small>{service.kind}</small></h4>
        <p>{service.network_boundary}</p>
        <Lines label="Components" values={service.component_ids} />
        <Lines label="Environments" values={service.environments} />
        <Lines label="Dependencies" values={service.dependencies} />
        <Lines label="Configuration names" values={service.environment_variables} />
        <Lines label="Secret references" values={service.secret_references} />
        {service.storage && <p><strong>Storage</strong> {service.storage}</p>}
        <p><strong>Health check</strong> {service.health_check}</p>
        <p><strong>Failure handling</strong> {service.failure_behavior}</p>
      </div>)}
    </Section>

    <Section id={sectionId("Operations")} title="Operational architecture">
      <Lines label="Monitoring recommendations" values={deployment?.monitoring_recommendations} />
      {!design.operational_controls?.length && <p>No operational controls recorded.</p>}
      {design.operational_controls?.map(control => <div key={control.id}>
        <h4>{control.name}</h4>
        <p>{control.description}</p>
        <p><strong>Responsible role</strong> {control.responsibility}</p>
        <Lines label="Services" values={control.service_ids} />
        <Lines label="Requirements" values={control.related_requirement_ids} />
      </div>)}
    </Section>

    <Section title="Architecture decisions" empty={arch.decisions?.length ? undefined : "No decisions recorded."}>
      {arch.decisions?.map(decision => <div key={decision.decision_id}>
        <h4>{decision.title} <StatusBadge status={decision.status} /></h4>
        <p>{decision.context}</p>
        <p>{decision.decision}</p>
        {decision.rationale && <p><strong>Rationale</strong> {decision.rationale}</p>}
        <Lines label="Alternatives" values={decision.alternatives_considered} />
        <Lines label="Advantages" values={decision.advantages} />
        <Lines label="Trade-offs" values={decision.disadvantages} />
        <Lines label="Consequences" values={decision.consequences} />
        <Lines label="Requirements" values={decision.related_requirement_ids} />
      </div>)}
    </Section>

    <Section title="Requirement traceability" empty={traces.length ? undefined : "No traceability recorded for this version."}>
      {traces.map(([code, links]) => <div key={code}>
        <h4>{code}</h4>
        {Object.entries(links).map(([name, values]) => <Lines key={name} label={name.replaceAll("_", " ")} values={values} />)}
        {!links.components?.length && <p>Component mapping missing.</p>}
        {!links.objectives?.length && <p>No approved objective link recorded.</p>}
      </div>)}
    </Section>
  </div>;
}
