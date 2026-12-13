using System;
using System.Collections.Generic;
using System.Globalization;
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
            if (!IsValidProject(project))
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
                !IsValidName(name) ||
                !EngineValidation.IsValidId(template) ||
                !IsValidTimestamp(updatedAt))
                return false;

            if (!TryGet(id, out EngineProject project))
                return false;

            project.name = name.Trim();
            project.template = template.Trim();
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

        private static bool IsValidProject(EngineProject project)
        {
            return project != null &&
                EngineValidation.IsValidId(project.projectId) &&
                IsValidName(project.name) &&
                EngineValidation.IsValidId(project.template) &&
                IsValidTimestamp(project.createdAt) &&
                IsValidTimestamp(project.updatedAt);
        }

        private static bool IsValidName(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Trim().Length > 128)
                return false;

            for (int i = 0; i < value.Length; i++)
            {
                if (char.IsControl(value[i]))
                    return false;
            }

            return true;
        }

        private static bool IsValidTimestamp(string value)
        {
            return !string.IsNullOrWhiteSpace(value) &&
                value.Length <= 64 &&
                DateTimeOffset.TryParse(value, CultureInfo.InvariantCulture,
                    DateTimeStyles.RoundtripKind, out _);
        }

        private void EnsureProjects()
        {
            if (projects == null)
                projects = new List<EngineProject>();
        }
    }
}
