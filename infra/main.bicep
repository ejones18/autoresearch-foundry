// Bicep template — deploys AML workspace + CPU compute cluster.
// Foundry project deployment is handled separately via azd or Foundry CLI.

targetScope = 'resourceGroup'

@description('Base name for resources (must be globally unique for storage)')
param baseName string

@description('Azure region')
param location string = resourceGroup().location

@description('VM size for compute cluster (must be available in region)')
param cpuVmSize string = 'Standard_D4s_v3'

@description('Max compute nodes')
param maxNodes int = 2

// ── Storage Account ──────────────────────────────────────────────
resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${baseName}storage'
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  tags: {
    SecurityControl: 'Ignore'
  }
  properties: {
    allowSharedKeyAccess: true
  }
}

// ── Key Vault ────────────────────────────────────────────────────
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${baseName}-kv'
  location: location
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableRbacAuthorization: true
  }
}

// ── Application Insights ─────────────────────────────────────────
resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${baseName}-ai'
  location: location
  kind: 'web'
  properties: { Application_Type: 'web' }
}

// ── Azure ML Workspace ───────────────────────────────────────────
resource mlWorkspace 'Microsoft.MachineLearningServices/workspaces@2024-04-01' = {
  name: '${baseName}-ml'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    storageAccount: storageAccount.id
    keyVault: keyVault.id
    applicationInsights: appInsights.id
  }
}

// ── CPU Compute Cluster (spot, scale-to-zero) ────────────────────
resource cpuCluster 'Microsoft.MachineLearningServices/workspaces/computes@2024-04-01' = {
  parent: mlWorkspace
  name: 'cpu-autoresearch'
  location: location
  properties: {
    computeType: 'AmlCompute'
    properties: {
      vmSize: cpuVmSize
      vmPriority: 'LowPriority'
      scaleSettings: {
        minNodeCount: 0
        maxNodeCount: maxNodes
        nodeIdleTimeBeforeScaleDown: 'PT2M'
      }
    }
  }
}

// ── Outputs ──────────────────────────────────────────────────────
output workspaceName string = mlWorkspace.name
output computeName string = cpuCluster.name
output storageAccountName string = storageAccount.name
