//go:build ee

package admin

import mpentity "ragflow/extensions/model-platform/backend/entity"

func init() {
	adminUserCreateTestModels = append(adminUserCreateTestModels, &mpentity.TenantReconcileRecord{})
}
