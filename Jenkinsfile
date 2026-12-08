@Library('jenkins-shared-library-nikita@main') _

javaK8sPipeline(
    appName       : 'demo-app',
    registry      : 'mycompany.jfrog.io',      // your JFrog host
    repo          : 'docker-local',            // Artifactory Docker repo
    namespace     : 'demo',
    k8sDeployment : 'demo-app',
    sonarProject  : 'demo-app',
    sonarServer   : 'sonarqube',               // name in Manage Jenkins > System
    jfrogCredsId  : 'jfrog-creds',
    kubeCredsId   : 'kubeconfig'
)
