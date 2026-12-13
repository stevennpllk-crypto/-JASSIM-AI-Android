using System;
using System.Collections.Generic;
using UnityEngine;

namespace JASSIM.UnityEngine
{
    [CreateAssetMenu(menuName = "JASSIM/Project Catalog", fileName = "ProjectCatalog")]
    public sealed class ProjectCatalog : ScriptableObject
    {
        [SerializeField] private List<EngineProject> projects = new List<EngineProject>();

        public IReadOnlyList<EngineProject> Projects
        {
            get
            {
                EnsureProjects();
                return projects;
            }
        }

        public bool TryAdd(EngineProject project)
        {
            EnsureProjects();
            if (project == null || !EngineValidation.IsValidId(project.projectId))
                return false;

            for (int i = 0; i < projects.Count; i++)
            {
                EngineProject existing = projects[i];
                if (existing != null &&
                    string.Equals(existing.projectId, project.projectId, StringComparison.OrdinalIgnoreCase))
                    return false;
            }

            projects.Add(project);
            return true;
        }

        public bool TryGet(string id, out EngineProject project)
        {
            EnsureProjects();
            project = null;
            if (!EngineValidation.IsValidId(id))
                return false;

            for (int i = 0; i < projects.Count; i++)
            {
                EngineProject candidate = projects[i];
                if (candidate != null &&
                    string.Equals(candidate.projectId, id, StringComparison.OrdinalIgnoreCase))
                {
                    project = candidate;
                    return true;
                }
            }

            return false;
        }

        public bool TryUpdate(string id, string name, string template, string updatedAt)
        {
            EnsureProjects();
            if (!EngineValidation.IsValidId(id) ||
                string.IsNullOrWhiteSpace(name) || name.Length > 128 ||
                !EngineValidation.IsValidId(template) ||
                string.IsNullOrWhiteSpace(updatedAt) || updatedAt.Length > 64)
                return false;

            if (!TryGet(id, out EngineProject project))
                return false;

            project.name = name.Trim();
            project.template = template;
            project.updatedAt = updatedAt;
            return true;
        }

        public bool TryRemove(string id, out EngineProject removedProject)
        {
            EnsureProjects();
            removedProject = null;
            if (!EngineValidation.IsValidId(id))
                return false;

            for (int i = 0; i < projects.Count; i++)
            {
                EngineProject candidate = projects[i];
                if (candidate == null ||
                    !string.Equals(candidate.projectId, id, StringComparison.OrdinalIgnoreCase))
                    continue;

                removedProject = candidate;
                projects.RemoveAt(i);
                return true;
            }

            return false;
        }

        private void EnsureProjects()
        {
            if (projects == null)
                projects = new List<EngineProject>();
        }
    }
}
